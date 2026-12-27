#!/usr/bin/env python3
"""Accumulate the repository's AI token usage in a CSV and render cost.md.

Standard library only. Run from the root of the project to analyse.
"""

import argparse
import csv
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

KEY = ("ferramenta", "sessao", "modelo", "mes", "tarifa")
COUNTERS = (
    "mensagens",
    "input",
    "output",
    "reasoning",
    "cache_write_5m",
    "cache_write_1h",
    "cache_read",
)
COLUMNS = KEY + COUNTERS + ("custo_usd",)
PRICED = ("input", "output", "cache_write_5m", "cache_write_1h", "cache_read")
LONG_PROMPT = 100_000
PRICES_FILE = Path(__file__).resolve().parent.parent / "prices.csv"


class CostError(Exception):
    """A problem that must stop the run before any file is written."""


# --- Which sessions belong to this repository -------------------------------


def git(directory, *args):
    try:
        result = subprocess.run(
            ["git", "-C", str(directory), *args], capture_output=True, text=True
        )
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def common_dir(directory):
    """Git directory shared by a repository and all of its worktrees."""
    found = git(directory, "rev-parse", "--git-common-dir")
    return (Path(directory) / found).resolve() if found else None


class Repository:
    def __init__(self, directory, home):
        directory = Path(directory).resolve()
        self.root = Path(git(directory, "rev-parse", "--show-toplevel") or directory)
        self.common = common_dir(self.root)
        # From inside a worktree, the main checkout is still the reference.
        is_dot_git = self.common is not None and self.common.name == ".git"
        main = self.common.parent if is_dot_git else self.root
        self.name = main.name
        self.locations = [
            self.root,
            main,
            home / "orca/workspaces" / main.name,
            home / ".herdr/worktrees" / main.name,
        ]
        listed = git(self.root, "worktree", "list", "--porcelain") or ""
        for line in listed.splitlines():
            if line.startswith("worktree "):
                self.locations.append(Path(line[len("worktree "):]))
        self._known = {}

    def owns(self, directory):
        if directory not in self._known:
            self._known[directory] = self._owns(Path(directory))
        return self._known[directory]

    def _owns(self, path):
        if self.common and path.is_dir():
            other = common_dir(path)
            if other:
                return other == self.common
        # Removed worktrees can only be recognised by where they used to be.
        return any(path.is_relative_to(place) for place in self.locations)


# --- Collectors --------------------------------------------------------------


def new_row():
    return {**dict.fromkeys(COUNTERS, 0), "custo_usd": None}


def read_transcript(path, warnings):
    entries, broken = [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as lines:
            for line in lines:
                if '"usage"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    broken += 1
                    continue
                if isinstance(entry, dict):
                    entries.append(entry)
    except OSError as error:
        warnings.append(f"Claude: transcript {path.name} não pôde ser lido ({error.strerror}).")
    if broken:
        warnings.append(f"Claude: {broken} linha(s) ilegível(is) em {path.name}.")
    return entries


def session_cwd(files):
    """First working directory recorded, without reading whole transcripts."""
    for path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    if '"cwd"' not in line:
                        continue
                    try:
                        cwd = json.loads(line).get("cwd")
                    except (ValueError, AttributeError):
                        continue
                    if cwd:
                        return cwd
        except OSError:
            continue
    return None


def claude_rate(usage):
    if usage.get("speed") == "fast":
        return "rapida"
    prompt = sum(
        usage.get(name) or 0
        for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    return "longa" if prompt > LONG_PROMPT else "padrao"


def collect_claude(projects, repository, warnings):
    if not projects.is_dir():
        warnings.append("Claude: nenhuma pasta de sessões encontrada nesta máquina.")
        return {}

    sessions = defaultdict(list)
    for path in sorted(projects.glob("*/**/*.jsonl")):
        parts = path.relative_to(projects).parts
        # <project>/<session>.jsonl, with subagents under <project>/<session>/
        session = path.stem if len(parts) == 2 else parts[1]
        sessions[parts[0], session].append(path)

    # One response spans several lines repeating the same usage: keep one per id.
    responses = {}
    for (_, session), files in sessions.items():
        files.sort(key=lambda path: (path.stem != session, path))
        cwd = session_cwd(files)
        if not cwd or not repository.owns(cwd):
            continue
        for path in files:
            for entry in read_transcript(path, warnings):
                message = entry.get("message")
                if entry.get("type") != "assistant" or not isinstance(message, dict):
                    continue
                usage, model = message.get("usage"), message.get("model")
                stamp, identifier = entry.get("timestamp"), message.get("id")
                if usage and model != "<synthetic>" and stamp and identifier:
                    owner = responses.get(identifier, (session,))[0]
                    responses[identifier] = (owner, model or "desconhecido", stamp, usage)

    rows = defaultdict(new_row)
    for session, model, stamp, usage in responses.values():
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        month = moment.astimezone(timezone.utc).strftime("%Y-%m")
        row = rows["claude", session, model, month, claude_rate(usage)]
        written = usage.get("cache_creation_input_tokens") or 0
        one_hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
        row["mensagens"] += 1
        row["input"] += usage.get("input_tokens") or 0
        row["output"] += usage.get("output_tokens") or 0
        row["cache_write_5m"] += written - one_hour
        row["cache_write_1h"] += one_hour
        row["cache_read"] += usage.get("cache_read_input_tokens") or 0
    return dict(rows)


OPENCODE_QUERY = """
SELECT time_created,
       json_extract(data, '$.providerID'), json_extract(data, '$.modelID'),
       json_extract(data, '$.cost'),
       json_extract(data, '$.tokens.input'), json_extract(data, '$.tokens.output'),
       json_extract(data, '$.tokens.reasoning'),
       json_extract(data, '$.tokens.cache.write'), json_extract(data, '$.tokens.cache.read')
FROM message
WHERE session_id = ? AND json_extract(data, '$.role') = 'assistant'
ORDER BY time_created, id
"""


def collect_opencode(database, repository, warnings):
    if not database.is_file():
        warnings.append("OpenCode: nenhum banco de sessões encontrado nesta máquina.")
        return {}

    rows = defaultdict(new_row)
    try:
        connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            sessions = connection.execute("SELECT id, directory FROM session").fetchall()
            for session, directory in sessions:
                if not repository.owns(directory):
                    continue
                for found in connection.execute(OPENCODE_QUERY, (session,)):
                    created, provider, model, cost, *tokens = found
                    tokens = [value or 0 for value in tokens]
                    moment = datetime.fromtimestamp(created / 1000, timezone.utc)
                    name = f"{provider or 'desconhecido'}/{model or 'desconhecido'}"
                    key = ("opencode", session, name, moment.strftime("%Y-%m"), "padrao")
                    row = rows[key]
                    row["mensagens"] += 1
                    row["custo_usd"] = (row["custo_usd"] or 0) + (cost or 0)
                    # OpenCode does not record the cache TTL.
                    counters = ("input", "output", "reasoning", "cache_write_5m", "cache_read")
                    for counter, value in zip(counters, tokens):
                        row[counter] += value
        finally:
            connection.close()
    except sqlite3.Error as error:
        warnings.append(f"OpenCode: o banco não pôde ser lido ({error}); dados não atualizados.")
        return {}
    for row in rows.values():
        row["custo_usd"] = round(row["custo_usd"], 6)
    return dict(rows)


# --- History -----------------------------------------------------------------


def merge(history, collected):
    """Keep the most complete version of each row; never drop history."""
    for key, row in collected.items():
        if key not in history or row["mensagens"] >= history[key]["mensagens"]:
            history[key] = row
    return history


def load_usage(path):
    history = {}
    if not path.exists():
        return history
    with open(path, encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        missing = set(KEY + ("mensagens",)) - set(reader.fieldnames or ())
        if missing:
            raise CostError(f"{path}: faltam as colunas {', '.join(sorted(missing))}.")
        for record in reader:
            try:
                key = tuple(record[name] for name in KEY)
                if not all(key) or not re.fullmatch(r"\d{4}-\d{2}", record["mes"]):
                    raise ValueError
                row = {name: int(record.get(name) or 0) for name in COUNTERS}
                cost = record.get("custo_usd")
                row["custo_usd"] = float(cost) if cost else None
            except (TypeError, ValueError):
                raise CostError(
                    f"{path}, linha {reader.line_num}: linha inválida. "
                    "Corrija-a (ou remova marcadores de conflito) e rode de novo."
                ) from None
            merge(history, {key: row})
    return history


def write_atomically(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with open(temporary, "w", encoding="utf-8", newline="") as file:
        file.write(content)
    os.replace(temporary, path)


def usage_csv(history):
    lines = [COLUMNS]
    for key, row in sorted(history.items()):
        cost = "" if row["custo_usd"] is None else f"{row['custo_usd']:.6f}"
        lines.append(key + tuple(str(row[name]) for name in COUNTERS) + (cost,))
    return "".join(",".join(map(csv_field, line)) + "\n" for line in lines)


def csv_field(value):
    return '"' + value.replace('"', '""') + '"' if re.search(r'[",\r\n]', value) else value


# --- Prices ------------------------------------------------------------------


def load_prices(path):
    prices = defaultdict(list)
    with open(path, encoding="utf-8", newline="") as file:
        for record in csv.DictReader(file):
            record.update({name: float(record[name]) for name in PRICED})
            prices[record["modelo"], record["tarifa"]].append(record)
    for versions in prices.values():
        versions.sort(key=lambda record: record["vigente_desde"])
    return prices


def find_price(prices, model, rate, month):
    model = re.sub(r"-\d{8}$", "", model)  # dated snapshot of the same model
    versions = prices.get((model, rate))
    if versions is None and rate == "longa":
        versions = prices.get((model, "padrao"))
    valid = [record for record in versions or () if record["vigente_desde"] <= month]
    return valid[-1] if valid else None


def row_cost(key, row, prices):
    """Return (cost or None when unpriced, price record used)."""
    if row["custo_usd"] is not None:
        return row["custo_usd"], None
    _, _, model, month, rate = key
    price = find_price(prices, model, rate, month)
    if price is None:
        return None, None
    return sum(row[name] * price[name] for name in PRICED) / 1_000_000, price


# --- Report ------------------------------------------------------------------


def number(value, decimals=0):
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def money(value):
    return "US$ " + number(value, 2 if value >= 1 or value == 0 else 4)


def table(headers, rows, left=1):
    align = ["---"] * left + ["---:"] * (len(headers) - left)
    return "\n".join("| " + " | ".join(line) + " |" for line in [headers, align, *rows])


class Group:
    def __init__(self):
        self.cost = 0
        self.unpriced = 0
        self.priced = 0
        self.sessions = set()
        self.totals = dict.fromkeys(COUNTERS, 0)

    def add(self, key, row, cost):
        self.sessions.add(key[:2])
        for name in COUNTERS:
            self.totals[name] += row[name]
        if cost is None:
            self.unpriced += 1
        else:
            self.priced += 1
            self.cost += cost

    def label(self):
        if not self.unpriced:
            return money(self.cost)
        return f"{money(self.cost)} + sem preço" if self.priced else "sem preço"

    def cells(self):
        total = self.totals
        written = total["cache_write_5m"] + total["cache_write_1h"]
        counts = (
            total["mensagens"],
            total["input"],
            total["output"] + total["reasoning"],
            written,
            total["cache_read"],
        )
        return [number(len(self.sessions)), *map(number, counts), self.label()]


TOOL_NAMES = {"claude": "Claude Code", "opencode": "OpenCode"}
MEASURES = ["Sessões", "Mensagens", "Input", "Output", "Cache write", "Cache read", "Custo"]


def report(name, history, prices, warnings, today):
    total = Group()
    months, tools, models = (defaultdict(Group) for _ in range(3))
    used, unpriced = {}, set()
    for key, row in sorted(history.items()):
        tool, _, model, month, rate = key
        cost, price = row_cost(key, row, prices)
        for group in (total, months[month], tools[tool], models[tool, model]):
            group.add(key, row, cost)
        if price:
            used[price["modelo"], price["tarifa"], price["vigente_desde"]] = price
        elif cost is None:
            unpriced.add(f"`{model}` (tarifa {rate})")

    parts = [
        f"# Custo da aplicação — {name}",
        "Gerado pela skill `application-cost` a partir de `cost_usage.csv`. "
        "Não edite: o arquivo é sobrescrito a cada atualização.",
        f"- **Atualizado em:** {today:%d/%m/%Y}\n"
        "- **Comando:** `python3 .agents-bootstrap/skills/application-cost/scripts/update_cost.py`\n"
        f"- **Período com dados:** {min(months)} a {max(months)}\n"
        f"- **Total estimado:** **{total.label()}**",
    ]
    if unpriced:
        parts.append(
            "> **Total incompleto.** Fora da soma, por falta de preço: "
            + ", ".join(sorted(unpriced)) + "."
        )
    if warnings:
        parts.append("**Avisos da última coleta**\n\n" + "\n".join(f"- {w}" for w in warnings))
    parts += [
        "## Por mês",
        table(["Mês", *MEASURES], [[m, *months[m].cells()] for m in sorted(months)]),
        "## Por ferramenta",
        table(
            ["Ferramenta", *MEASURES],
            [[TOOL_NAMES.get(t, t), *tools[t].cells()] for t in sorted(tools)],
        ),
        "## Por modelo",
        table(
            ["Ferramenta", "Modelo", *MEASURES],
            [
                [TOOL_NAMES.get(t, t), f"`{m}`", *models[t, m].cells()]
                for t, m in sorted(models, key=lambda item: (-models[item].cost, item))
            ],
            left=2,
        ),
    ]
    if used:
        headers = ["Modelo", "Tarifa", "Desde", "Input", "Output", "Cache write 5 min",
                   "Cache write 1 h", "Cache read"]
        lines = [
            [f"`{p['modelo']}`", p["tarifa"], p["vigente_desde"] or "lançamento",
             *(number(p[column], 3) for column in PRICED)]
            for _, p in sorted(used.items())
        ]
        sources = sorted({(p["fonte"], p["consultado_em"]) for p in used.values()})
        parts += [
            "## Preços aplicados",
            "US$ por 1 milhão de tokens. Tarifa `longa`: prompt acima de 100 mil tokens.",
            table(headers, lines, left=3),
            "\n".join(f"Fonte: {url} (consultada em {when})." for url, when in sources),
        ]
    parts += [
        "## Como ler",
        "- O custo do Claude é o equivalente a preço de API, não o valor pago em assinatura.\n"
        "- O custo do OpenCode é o que ele próprio registra; modelos gratuitos aparecem com zero.\n"
        "- Output inclui os tokens de raciocínio.\n"
        "- Entram subagentes e worktrees, inclusive as já removidas. Sessões apagadas antes da "
        "primeira coleta não entram.\n"
        "- Não entram buscas na web cobradas à parte nem outras ferramentas (Codex, Grok, Kilo).",
    ]
    return "\n\n".join(parts) + "\n"


# --- Command -----------------------------------------------------------------


def parse_args(argv):
    home = Path.home()
    claude = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude")
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    parser = argparse.ArgumentParser(description="Atualiza docs/application/cost.md.")
    parser.add_argument("--dir", type=Path, default=Path.cwd(), help="raiz do projeto")
    parser.add_argument("--claude-dir", type=Path, default=claude / "projects")
    parser.add_argument("--opencode-db", type=Path, default=data / "opencode/opencode.db")
    parser.add_argument("--home", type=Path, default=home, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    repository = Repository(args.dir, args.home)
    output = repository.root / "docs/application"
    warnings = []
    try:
        history = load_usage(output / "cost_usage.csv")
        merge(history, collect_claude(args.claude_dir, repository, warnings))
        merge(history, collect_opencode(args.opencode_db, repository, warnings))
        for warning in warnings:
            print(f"Aviso: {warning}", file=sys.stderr)
        if not history:
            raise CostError("nenhuma sessão deste repositório foi encontrada; nada foi gravado.")
        content = report(
            repository.name, history, load_prices(PRICES_FILE), warnings, datetime.now()
        )
        write_atomically(output / "cost_usage.csv", usage_csv(history))
        write_atomically(output / "cost.md", content)
    except (CostError, OSError) as error:
        print(f"Erro: {error}", file=sys.stderr)
        return 1
    print(f"{output / 'cost.md'} atualizado ({len(history)} linhas no histórico).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
