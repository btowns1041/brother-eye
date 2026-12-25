import copy

import pytest
import yaml

from ontology.loader import ONTOLOGY_FILE, OntologyError, load_ontology

REAL_CONFIG = yaml.safe_load(ONTOLOGY_FILE.read_text(encoding="utf-8"))


@pytest.fixture
def config():
    """A copy of the real config that a test can safely break."""
    return copy.deepcopy(REAL_CONFIG)


@pytest.fixture
def load(tmp_path):
    """Save a config to a temporary file and load it."""

    def _load(config):
        path = tmp_path / "ontology.yaml"
        path.write_text(yaml.safe_dump(config), encoding="utf-8")
        return load_ontology(path)

    return _load


def test_active_types_are_the_built_types():
    ontology = load_ontology()
    assert set(ontology.active_objects) == {
        "Drone", "Flight", "Position", "Alert", "Operator",
        "Command", "TelemetryMessage", "Proposal",
    }
    assert set(ontology.active_links) == {
        "flew", "recorded", "triggered", "decided", "affected_nearby",
        "received", "sent", "suggested",
    }


def test_planned_types_are_loaded_but_not_active(config, load):
    config["object_types"]["Proposal"]["status"] = "planned"
    config["link_types"]["suggested"]["status"] = "planned"
    ontology = load(config)
    assert "Proposal" in ontology.object_types
    assert "Proposal" not in ontology.active_objects


def test_decided_link_carries_the_decision():
    decided = load_ontology().link_types["decided"]
    assert (decided.from_object, decided.to_object) == ("Operator", "Alert")
    assert decided.link_table.table == "decisions"
    assert decided.properties["decision"].values == ["approved", "rejected"]


def test_passwords_and_attack_labels_are_not_exposed():
    ontology = load_ontology()
    tables = {o.table for o in ontology.object_types.values()}
    names = {p for o in ontology.object_types.values() for p in o.properties}
    assert not {"attack_labels", "attack_windows"} & tables
    assert not any("password" in name or "spoofed" in name for name in names)


def test_unknown_object_in_link(config, load):
    config["link_types"]["flew"]["to"] = "Spaceship"
    with pytest.raises(OntologyError, match="unknown object type 'Spaceship'"):
        load(config)


def test_active_link_to_planned_object(config, load):
    config["object_types"]["Command"]["status"] = "planned"
    with pytest.raises(OntologyError, match="uses planned object type 'Command'"):
        load(config)


def test_foreign_key_column_that_does_not_exist(config, load):
    config["link_types"]["flew"]["foreign_key"]["column"] = "pilot_id"
    with pytest.raises(OntologyError, match="flights.pilot_id"):
        load(config)


def test_link_with_two_kinds_of_storage(config, load):
    config["link_types"]["flew"]["computed"] = "something"
    with pytest.raises(OntologyError, match="exactly one of"):
        load(config)


def test_title_property_that_does_not_exist(config, load):
    config["object_types"]["Drone"]["title_property"] = "nickname"
    with pytest.raises(OntologyError, match="'nickname' is not one of its properties"):
        load(config)


def test_enum_without_values(config, load):
    del config["object_types"]["Alert"]["properties"]["status"]["values"]
    with pytest.raises(OntologyError, match="needs a list of values"):
        load(config)


def test_misspelled_key(config, load):
    config["object_types"]["Drone"]["tabel"] = "drones"
    with pytest.raises(OntologyError, match="tabel"):
        load(config)


def test_unsafe_table_name(config, load):
    config["object_types"]["Drone"]["table"] = "drones; DROP TABLE users"
    with pytest.raises(OntologyError, match="should match pattern"):
        load(config)


def test_duplicate_key(tmp_path):
    path = tmp_path / "ontology.yaml"
    path.write_text("version: 1\nversion: 1\n", encoding="utf-8")
    with pytest.raises(OntologyError, match="duplicate key 'version'"):
        load_ontology(path)


def test_missing_file(tmp_path):
    with pytest.raises(OntologyError, match="Could not load"):
        load_ontology(tmp_path / "missing.yaml")
