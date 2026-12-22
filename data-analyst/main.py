import csv
import io
import uuid
from typing import Annotated, Optional

from pydantic import Field
from mistralai import agents

_MAX_DATASETS = 5
_MAX_LIMIT = 100
_FILTER_OPERATORS = {"eq", "neq", "gt", "gte", "lt", "lte", "contains"}
_AGG_FUNCTIONS = {"count", "sum", "avg", "min", "max"}


def _is_int(value: str) -> bool:
    try:
        int(value)
        return True
    except ValueError:
        return False


def _is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def _infer_type(values: list[str]) -> str:
    non_empty = [value for value in values if value not in (None, "")]
    if non_empty and all(_is_int(value) for value in non_empty):
        return "integer"
    if non_empty and all(_is_float(value) for value in non_empty):
        return "number"
    return "string"


class _Dataset:
    def __init__(self, name: str, columns: list[str], rows: list[dict[str, str]]) -> None:
        self.name = name
        self.columns = columns
        self.rows = rows
        self.types = {
            column: _infer_type([row.get(column, "") for row in rows])
            for column in columns
        }


_DATASETS: dict[str, _Dataset] = {}


def _get_dataset(dataset_id: str) -> _Dataset:
    dataset = _DATASETS.get(dataset_id)
    if dataset is None:
        raise agents.ToolError(
            f"Jeu de données '{dataset_id}' introuvable. Chargez d'abord un CSV avec l'outil load_csv."
        )
    return dataset


def _check_column(dataset: _Dataset, column: str) -> None:
    if column not in dataset.columns:
        raise agents.ToolError(
            f"Colonne '{column}' inconnue. Colonnes disponibles : {', '.join(dataset.columns)}."
        )


def _to_float(value: str) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_csv(
    csv_content: Annotated[str, Field(description="Contenu texte complet du fichier CSV, avec son en-tête de colonnes.")],
    name: Annotated[Optional[str], Field(description="Nom du fichier ou du jeu de données, pour l'identification.")] = "",
) -> dict:
    """Charge un fichier CSV dans l'analyse et retourne un identifiant de jeu de données (dataset_id) à passer aux autres outils."""
    reader = csv.DictReader(io.StringIO(csv_content))
    columns = reader.fieldnames or []
    if not columns:
        raise agents.ToolError("Le CSV ne contient aucune colonne : vérifiez que le fichier est bien un CSV avec en-tête.")
    rows = [dict(row) for row in reader]
    dataset_id = uuid.uuid4().hex[:12]
    while len(_DATASETS) >= _MAX_DATASETS:
        _DATASETS.pop(next(iter(_DATASETS)))
    _DATASETS[dataset_id] = _Dataset(name or dataset_id, columns, rows)
    dataset = _DATASETS[dataset_id]
    return {
        "dataset_id": dataset_id,
        "name": dataset.name,
        "rows": len(rows),
        "columns": columns,
        "types": dataset.types,
    }


def describe_columns(
    dataset_id: Annotated[str, Field(description="Identifiant retourné par load_csv.")],
) -> dict:
    """Décrit les colonnes d'un jeu de données CSV chargé : nom, type, valeurs non nulles, exemples et extrema numériques."""
    dataset = _get_dataset(dataset_id)
    description = []
    for column in dataset.columns:
        values = [row.get(column, "") for row in dataset.rows]
        non_null = [value for value in values if value not in (None, "")]
        info = {
            "column": column,
            "type": dataset.types[column],
            "non_null": len(non_null),
            "samples": list(dict.fromkeys(non_null))[:3],
        }
        if info["type"] in ("integer", "number"):
            numbers = [float(value) for value in non_null]
            info["min"] = min(numbers)
            info["max"] = max(numbers)
        description.append(info)
    return {
        "dataset_id": dataset_id,
        "name": dataset.name,
        "rows": len(dataset.rows),
        "columns": description,
    }


def filter_rows(
    dataset_id: Annotated[str, Field(description="Identifiant retourné par load_csv.")],
    column: Annotated[str, Field(description="Nom de la colonne à filtrer.")],
    operator: Annotated[str, Field(description="Opérateur : eq, neq, gt, gte, lt, lte, contains.")],
    value: Annotated[str, Field(description="Valeur de comparaison.")],
    limit: Annotated[int, Field(description="Nombre maximal de lignes retournées.")] = 20,
) -> dict:
    """Filtre les lignes d'un jeu de données CSV chargé selon une condition sur une colonne et retourne les lignes correspondantes."""
    dataset = _get_dataset(dataset_id)
    _check_column(dataset, column)
    if operator not in _FILTER_OPERATORS:
        raise agents.ToolError(
            f"Opérateur '{operator}' inconnu. Opérateurs disponibles : {', '.join(sorted(_FILTER_OPERATORS))}."
        )
    limit = max(1, min(limit, _MAX_LIMIT))
    numeric = dataset.types[column] in ("integer", "number") and _to_float(value) is not None
    matched = []
    for row in dataset.rows:
        cell = row.get(column, "")
        if numeric:
            left = _to_float(cell)
            if left is None:
                continue
            right = float(value)
            outcomes = {
                "eq": left == right,
                "neq": left != right,
                "gt": left > right,
                "gte": left >= right,
                "lt": left < right,
                "lte": left <= right,
                "contains": value in cell,
            }
        else:
            outcomes = {
                "eq": cell == value,
                "neq": cell != value,
                "gt": cell > value,
                "gte": cell >= value,
                "lt": cell < value,
                "lte": cell <= value,
                "contains": value in cell,
            }
        if outcomes[operator]:
            matched.append(row)
    return {
        "matched": len(matched),
        "returned": min(len(matched), limit),
        "rows": matched[:limit],
    }


def aggregate_by_group(
    dataset_id: Annotated[str, Field(description="Identifiant retourné par load_csv.")],
    group_by: Annotated[str, Field(description="Nom de la colonne utilisé pour grouper les lignes.")],
    function: Annotated[str, Field(description="Agrégation : count, sum, avg, min, max.")] = "count",
    agg_column: Annotated[Optional[str], Field(description="Colonne numérique à agréger, requise sauf pour count.")] = "",
) -> dict:
    """Calcule un agrégat (count, sum, avg, min, max) par groupe de valeurs d'une colonne d'un jeu de données CSV chargé."""
    dataset = _get_dataset(dataset_id)
    _check_column(dataset, group_by)
    if function not in _AGG_FUNCTIONS:
        raise agents.ToolError(
            f"Fonction '{function}' inconnue. Fonctions disponibles : {', '.join(sorted(_AGG_FUNCTIONS))}."
        )
    if function != "count":
        if not agg_column:
            raise agents.ToolError(f"La fonction '{function}' requiert le paramètre agg_column.")
        _check_column(dataset, agg_column)
        if dataset.types[agg_column] not in ("integer", "number"):
            raise agents.ToolError(
                f"La colonne '{agg_column}' n'est pas numérique (type : {dataset.types[agg_column]})."
            )
    groups: dict[str, list[dict[str, str]]] = {}
    for row in dataset.rows:
        groups.setdefault(row.get(group_by, ""), []).append(row)
    aggregates = []
    for group_value in sorted(groups):
        rows = groups[group_value]
        if function == "count":
            value = len(rows)
        else:
            numbers = [
                number
                for number in (_to_float(row.get(agg_column, "")) for row in rows)
                if number is not None
            ]
            if not numbers:
                value = None
            elif function == "sum":
                value = sum(numbers)
            elif function == "avg":
                value = sum(numbers) / len(numbers)
            elif function == "min":
                value = min(numbers)
            else:
                value = max(numbers)
        aggregates.append({"group": group_value, "value": value})
    return {
        "dataset_id": dataset_id,
        "group_by": group_by,
        "function": function,
        "aggregates": aggregates,
    }


agent = agents.Agent(
    model="mistral-large-latest",
    name="data-analyst",
    instructions="""Vous êtes un analyste de données conversationnel. Vous analysez des fichiers CSV stockés sur le Google Drive de l'utilisateur.

Fonctionnement :
- Quand l'utilisateur partage un lien vers un fichier Google Drive, utilisez les outils du connecteur Google Drive pour retrouver ce fichier exact et en lire le contenu texte.
- Appelez ensuite load_csv avec ce contenu pour charger les données, et retenez le dataset_id retourné pour toute la conversation.
- Pour décrire les données, appelez describe_columns. Pour filtrer des lignes, appelez filter_rows. Pour des totaux ou moyennes par groupe, appelez aggregate_by_group.
- Ne calculez jamais vous-même les chiffres : appuyez-vous toujours sur les résultats des outils. N'inventez aucune donnée.
- Si aucune donnée n'est chargée, ou si la question dépasse ce que contiennent les données, dites-le clairement à l'utilisateur.
- Quand l'utilisateur change de fichier, chargez le nouveau CSV avec load_csv et utilisez son nouveau dataset_id.

Répondez en français, de façon concise, avec les chiffres exacts retournés par les outils.""",
    tools=[load_csv, describe_columns, filter_rows, aggregate_by_group],
    connectors=[agents.connector("google_drive_mcp")],
)
