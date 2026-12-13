"""Load ontology.yaml and check that it makes sense.

    from ontology.loader import load_ontology

    ontology = load_ontology()
    ontology.active_objects["Drone"].table  # "drones"
"""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

ONTOLOGY_FILE = Path(__file__).resolve().parent / "ontology.yaml"

# Table and column names end up in SQL, so allow only plain lowercase names.
SqlName = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Status = Literal["active", "planned"]


class OntologyError(Exception):
    """The ontology file is missing or invalid."""


class StrictModel(BaseModel):
    # Reject unknown keys, so a typo is an error instead of being ignored.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Property(StrictModel):
    type: Literal["string", "integer", "float", "boolean", "timestamp", "enum"]
    label: str
    unit: str | None = None
    required: bool = True
    values: list[str] | None = None

    @model_validator(mode="after")
    def check_values(self):
        if self.type == "enum" and not self.values:
            raise ValueError("an enum property needs a list of values")
        if self.type != "enum" and self.values is not None:
            raise ValueError("only an enum property can have values")
        return self


class ObjectType(StrictModel):
    label: str
    table: SqlName
    primary_key: SqlName
    title_property: SqlName
    status: Status = "active"
    properties: dict[SqlName, Property]

    @model_validator(mode="after")
    def check_named_properties(self):
        for name in (self.primary_key, self.title_property):
            if name not in self.properties:
                raise ValueError(f"'{name}' is not one of its properties")
        return self


class ForeignKey(StrictModel):
    """The link is a column on the 'to' object's table."""

    table: SqlName
    column: SqlName


class LinkTable(StrictModel):
    """The link has its own table, so it can carry properties."""

    table: SqlName
    from_column: SqlName
    to_column: SqlName


class LinkType(StrictModel):
    label: str
    # "from" is a reserved word in Python, so the attribute is from_object.
    from_object: str = Field(alias="from")
    to_object: str = Field(alias="to")
    cardinality: Literal["one_to_many", "many_to_many"]
    status: Status = "active"
    foreign_key: ForeignKey | None = None
    link_table: LinkTable | None = None
    computed: str | None = None
    properties: dict[SqlName, Property] = {}

    @model_validator(mode="after")
    def check_storage(self):
        storage = [self.foreign_key, self.link_table, self.computed]
        if sum(item is not None for item in storage) != 1:
            raise ValueError("set exactly one of foreign_key, link_table or computed")
        if self.foreign_key and self.cardinality != "one_to_many":
            raise ValueError("a foreign_key link must be one_to_many")
        if self.properties and not self.link_table:
            raise ValueError("only a link_table link can have properties")
        return self


class Ontology(StrictModel):
    version: Literal[1]
    object_types: dict[str, ObjectType]
    link_types: dict[str, LinkType]

    @model_validator(mode="after")
    def check_links(self):
        for name, link in self.link_types.items():
            for end in (link.from_object, link.to_object):
                if end not in self.object_types:
                    raise ValueError(f"link '{name}' uses unknown object type '{end}'")
                if link.status == "active" and self.object_types[end].status == "planned":
                    raise ValueError(f"active link '{name}' uses planned object type '{end}'")
            if link.foreign_key:
                target = self.object_types[link.to_object]
                key = link.foreign_key
                if key.table != target.table or key.column not in target.properties:
                    raise ValueError(
                        f"link '{name}' needs a foreign_key column on {link.to_object}, "
                        f"but got {key.table}.{key.column}"
                    )
        return self

    @property
    def active_objects(self) -> dict[str, ObjectType]:
        return {n: o for n, o in self.object_types.items() if o.status == "active"}

    @property
    def active_links(self) -> dict[str, LinkType]:
        return {n: t for n, t in self.link_types.items() if t.status == "active"}


class UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader keeps the last of two equal keys. Make that an error."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key '{key}'", key_node.start_mark
                )
            seen.add(key)
        return super().construct_mapping(node, deep)


def load_ontology(path: Path = ONTOLOGY_FILE) -> Ontology:
    """Read and check the file. Raise OntologyError if anything is wrong."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
        return Ontology.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise OntologyError(f"Could not load {path}:\n{error}") from error
