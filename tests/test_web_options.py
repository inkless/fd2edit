"""The GUI turns id-like fields into name pickers."""

from __future__ import annotations

import pytest

from fd2edit.image import Fd2Image, locate_exe
from fd2edit.web import EditorState


@pytest.fixture(scope="module")
def state():
    try:
        return EditorState(Fd2Image(locate_exe()))
    except Exception:
        pytest.skip("no FD2.EXE available")


def _field(row, name):
    return next(f for f in row["fields"] if f["name"] == name)


def test_spell_fields_are_named_pickers(state):
    f = _field(state.row("mofaxulie", 0), "spell_1")
    assert f["options"]
    assert f["options"][0] == {"value": -1, "label": "— (none)"}
    labels = {o["value"]: o["label"] for o in f["options"]}
    assert labels[f["value"]] != "— (none)"
    assert not labels[f["value"]].startswith("?spell")
    # every option must fit the field
    assert all(f["lo"] <= o["value"] <= f["hi"] for o in f["options"])


def test_shop_slots_are_item_pickers(state):
    f = _field(state.row("huowu", 0), "weapon_1")
    assert f["options"] and f["options"][0]["value"] == -1
    assert all(f["lo"] <= o["value"] <= f["hi"] for o in f["options"])
    assert len(f["options"]) > 200


def test_spell_tree_is_a_named_picker(state):
    f = _field(state.row("renwu", 0), "spell_tree")
    assert f["options"]
    assert any(o["label"] == "悠妮" for o in f["options"])
