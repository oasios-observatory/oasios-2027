"""
OASIOS Model Selection Script Tests.

Covers ``select_model.py``: .env editing, interactive menu selection, and
end-to-end flow with fake Ollama, input, output, and temporary .env files.
"""

import argparse
import os
import stat
from types import SimpleNamespace

import pytest

import select_model as sm

PRIMARY_MODEL = "Gemma3:4b"
SECONDARY_MODEL = "gemma3:1b"


# ======================================================================
# .env EDITING
# ======================================================================


class TestUpdateEnvText:
    def test_replaces_the_existing_line_and_keeps_everything_else(self):
        text = f"OLLAMA_HOST=http://localhost:11434\nOLLAMA_MODEL={PRIMARY_MODEL}\nLOG_LEVEL=INFO\n"
        assert sm.update_env_text(text, "OLLAMA_MODEL", PRIMARY_MODEL) == text

    def test_appends_when_missing(self):
        assert (
            sm.update_env_text("A=1\n", "OLLAMA_MODEL", "m:1")
            == "A=1\nOLLAMA_MODEL=m:1\n"
        )

    def test_adds_a_missing_trailing_newline_before_appending(self):
        assert (
            sm.update_env_text("A=1", "OLLAMA_MODEL", "m:1")
            == "A=1\nOLLAMA_MODEL=m:1\n"
        )

    def test_empty_file(self):
        assert sm.update_env_text("", "OLLAMA_MODEL", "m:1") == "OLLAMA_MODEL=m:1\n"

    def test_comments_are_left_alone(self):
        text = "# OLLAMA_MODEL=old\nA=1\n"
        out = sm.update_env_text(text, "OLLAMA_MODEL", "m:1")
        assert out == "# OLLAMA_MODEL=old\nA=1\nOLLAMA_MODEL=m:1\n"

    def test_export_prefix_and_spaces_are_recognised(self):
        out = sm.update_env_text(
            "export OLLAMA_MODEL = old\nA=1\n", "OLLAMA_MODEL", "m:1"
        )
        assert out == "OLLAMA_MODEL=m:1\nA=1\n"

    def test_duplicates_collapse_to_one_line(self):
        out = sm.update_env_text(
            "OLLAMA_MODEL=a\nX=1\nOLLAMA_MODEL=b\n", "OLLAMA_MODEL", "m:1"
        )
        assert out == "OLLAMA_MODEL=m:1\nX=1\n"

    def test_a_similarly_named_variable_is_not_touched(self):
        out = sm.update_env_text("OLLAMA_MODEL_BACKUP=keep\n", "OLLAMA_MODEL", "m:1")
        assert "OLLAMA_MODEL_BACKUP=keep" in out
        assert out.count("OLLAMA_MODEL=m:1") == 1

    @pytest.mark.parametrize(
        "bad",
        [
            "",
            "has space",
            "quote'",
            'dq"',
            "hash#tag",
            "new\nline",
            "A=1\nB=2",
            "semi;colon",
            "$(cmd)",
        ],
    )
    def test_invalid_model_names_are_rejected(self, bad):
        with pytest.raises(ValueError):
            sm.update_env_text("A=1\n", "OLLAMA_MODEL", bad)

    @pytest.mark.parametrize(
        "good",
        [PRIMARY_MODEL, SECONDARY_MODEL, "hf.co/user/model:Q4_K_M", "llama3.2:latest"],
    )
    def test_real_model_tags_are_accepted(self, good):
        assert sm.update_env_text("", "OLLAMA_MODEL", good) == f"OLLAMA_MODEL={good}\n"


class TestEnvFileValue:
    def test_last_assignment_wins(self):
        assert (
            sm.env_file_value("OLLAMA_MODEL=a\nOLLAMA_MODEL=b\n", "OLLAMA_MODEL") == "b"
        )

    def test_quotes_are_stripped(self):
        assert sm.env_file_value('OLLAMA_MODEL="a:1"\n', "OLLAMA_MODEL") == "a:1"
        assert sm.env_file_value("OLLAMA_MODEL='a:1'\n", "OLLAMA_MODEL") == "a:1"

    def test_missing_and_commented_return_none(self):
        assert sm.env_file_value("A=1\n", "OLLAMA_MODEL") is None
        assert sm.env_file_value("# OLLAMA_MODEL=a\n", "OLLAMA_MODEL") is None


class TestWriteEnvAtomic:
    def test_creates_a_private_file(self, tmp_path):
        path = tmp_path / ".env"
        sm.write_env_atomic(path, "A=1\n")
        assert path.read_text() == "A=1\n"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600

    def test_keeps_the_existing_permissions(self, tmp_path):
        path = tmp_path / ".env"
        path.write_text("A=1\n")
        os.chmod(path, 0o640)
        sm.write_env_atomic(path, "A=2\n")
        assert path.read_text() == "A=2\n"
        assert stat.S_IMODE(path.stat().st_mode) == 0o640

    def test_no_temporary_files_are_left_behind(self, tmp_path):
        path = tmp_path / ".env"
        sm.write_env_atomic(path, "A=1\n")
        assert [p.name for p in tmp_path.iterdir()] == [".env"]


# ======================================================================
# MENU
# ======================================================================


class TestMenu:
    NAMES = ["llama3.2:latest", SECONDARY_MODEL, PRIMARY_MODEL]

    def _ask(self, answers):
        feed = iter(answers)
        return lambda prompt: next(feed)

    def test_number(self):
        assert (
            sm.choose_model(self.NAMES, PRIMARY_MODEL, self._ask(["3"]), lambda m: None)
            == PRIMARY_MODEL
        )

    def test_exact_name(self):
        assert (
            sm.choose_model(
                self.NAMES, None, self._ask([PRIMARY_MODEL]), lambda m: None
            )
            == PRIMARY_MODEL
        )

    def test_name_without_tag_resolves_to_latest(self):
        assert (
            sm.choose_model(self.NAMES, None, self._ask(["llama3.2"]), lambda m: None)
            == "llama3.2:latest"
        )

    def test_enter_keeps_the_current_model(self):
        assert (
            sm.choose_model(self.NAMES, PRIMARY_MODEL, self._ask([""]), lambda m: None)
            == PRIMARY_MODEL
        )

    def test_quit(self):
        assert (
            sm.choose_model(self.NAMES, PRIMARY_MODEL, self._ask(["q"]), lambda m: None)
            is None
        )

    def test_invalid_answers_are_retried(self):
        said = []
        chosen = sm.choose_model(
            self.NAMES, None, self._ask(["9", "nope", "1"]), said.append
        )
        assert chosen == "llama3.2:latest"
        assert len(said) == 2

    def test_gives_up_after_three_invalid_answers(self):
        assert (
            sm.choose_model(
                self.NAMES, None, self._ask(["x", "y", "z"]), lambda m: None
            )
            is None
        )

    def test_enter_without_a_current_model_asks_again(self):
        assert (
            sm.choose_model(self.NAMES, None, self._ask(["", "2"]), lambda m: None)
            == SECONDARY_MODEL
        )

    def test_menu_lines_mark_the_current_model_and_show_sizes(self):
        lines = sm.format_models([("a:1", 1_900_000_000), ("b:2", None)], "a:1")
        assert "1.9 GB" in lines[0] and "(current)" in lines[0]
        assert "(current)" not in lines[1] and "?" in lines[1]


# ======================================================================
# COMPLETE FLOW
# ======================================================================


class FakeClient:
    def __init__(self, models=None, connected=True):
        self.connected = connected
        self.models = (
            models
            if models is not None
            else [
                SimpleNamespace(name=SECONDARY_MODEL, size=1_100_000_000),
                SimpleNamespace(name=PRIMARY_MODEL, size=3_300_000_000),
            ]
        )

    def check_connection(self):
        return self.connected

    def list_models(self):
        return self.models


class FakeConfig:
    def __init__(self, model=PRIMARY_MODEL):
        self.model = model

    def get(self, key, default=None):
        return self.model if key == "ollama.model" else default


@pytest.fixture
def env_path(tmp_path):
    path = tmp_path / ".env"
    path.write_text("OLLAMA_HOST=http://localhost:11434\n")
    return path


@pytest.fixture
def harness(env_path):
    """Run the script with fakes; returns execute callable with .said, .answers, .smoke_calls."""
    said, answers, smoke_calls = [], [], []

    def execute(
        argv,
        *,
        client=None,
        config=None,
        smoke=(True, "ok"),
        verify=None,
        shell_env=None,
        env=None,
    ):
        args = argparse.Namespace(list=False, set=None, no_test=False)
        for key, value in argv.items():
            setattr(args, key, value)
        feed = iter(answers)

        def smoke_test(cfg, model):
            smoke_calls.append(model)
            return smoke

        return sm.run(
            args,
            config=config or FakeConfig(),
            client=client or FakeClient(),
            ask=lambda prompt: next(feed),
            say=said.append,
            smoke_test=smoke_test,
            verify=(
                verify if verify is not None else (lambda: _last_saved(env or env_path))
            ),
            env_path=env or env_path,
            shell_env=shell_env or {},
        )

    execute.said = said
    execute.answers = answers
    execute.smoke_calls = smoke_calls
    return execute


def _last_saved(path):
    return sm.env_file_value(path.read_text(), "OLLAMA_MODEL")


class TestFlow:
    def test_interactive_choice_is_tested_and_saved(self, harness, env_path):
        harness.answers.append("2")
        assert harness({}) == 0
        assert harness.smoke_calls == [SECONDARY_MODEL]
        text = env_path.read_text()
        assert f"OLLAMA_MODEL={SECONDARY_MODEL}" in text
        assert "OLLAMA_HOST=http://localhost:11434" in text
        assert any("Verified" in line for line in harness.said)

    def test_unreachable_ollama_changes_nothing(self, harness, env_path):
        before = env_path.read_text()
        assert harness({}, client=FakeClient(connected=False)) == 1
        assert env_path.read_text() == before

    def test_no_installed_models(self, harness, env_path):
        before = env_path.read_text()
        assert harness({}, client=FakeClient(models=[])) == 1
        assert env_path.read_text() == before

    def test_list_only_never_asks_or_writes(self, harness, env_path):
        before = env_path.read_text()
        assert harness({"list": True}) == 0
        assert env_path.read_text() == before
        assert harness.smoke_calls == []
        assert any("Installed Ollama models" in line for line in harness.said)

    def test_quitting_changes_nothing(self, harness, env_path):
        before = env_path.read_text()
        harness.answers.append("q")
        assert harness({}) == 0
        assert env_path.read_text() == before

    def test_set_with_an_installed_model(self, harness, env_path):
        assert harness({"set": PRIMARY_MODEL}) == 0
        assert f"OLLAMA_MODEL={PRIMARY_MODEL}" in env_path.read_text()

    def test_set_resolves_a_name_without_a_tag(self, harness, env_path):
        client = FakeClient(
            models=[SimpleNamespace(name="llama3.2:latest", size=2_000_000_000)]
        )
        assert harness({"set": "llama3.2"}, client=client) == 0
        assert "OLLAMA_MODEL=llama3.2:latest" in env_path.read_text()

    def test_set_with_a_model_that_is_not_installed(self, harness, env_path):
        before = env_path.read_text()
        assert harness({"set": "mystery:1b"}) == 1
        assert env_path.read_text() == before
        assert harness.smoke_calls == []

    def test_a_failing_test_blocks_saving_in_set_mode(self, harness, env_path):
        before = env_path.read_text()
        assert harness({"set": PRIMARY_MODEL}, smoke=(False, "no JSON support")) == 1
        assert env_path.read_text() == before

    def test_a_failing_test_can_be_overridden_interactively(self, harness, env_path):
        harness.answers.extend(["2", "y"])
        assert harness({}, smoke=(False, "slow")) == 0
        assert f"OLLAMA_MODEL={SECONDARY_MODEL}" in env_path.read_text()

    def test_a_failing_test_is_declined_by_default(self, harness, env_path):
        before = env_path.read_text()
        harness.answers.extend(["2", ""])
        assert harness({}, smoke=(False, "slow")) == 1
        assert env_path.read_text() == before

    def test_no_test_skips_the_smoke_test(self, harness, env_path):
        assert harness({"set": PRIMARY_MODEL, "no_test": True}) == 0
        assert harness.smoke_calls == []

    def test_an_already_saved_model_is_not_rewritten(self, harness, env_path):
        env_path.write_text(f"OLLAMA_MODEL={PRIMARY_MODEL}\n")
        assert harness({"set": PRIMARY_MODEL}, config=FakeConfig(PRIMARY_MODEL)) == 0
        assert any("already saved" in line for line in harness.said)

    def test_choosing_the_default_model_still_writes_it_explicitly(
        self, harness, env_path
    ):
        assert harness({"set": PRIMARY_MODEL}, config=FakeConfig(PRIMARY_MODEL)) == 0
        assert f"OLLAMA_MODEL={PRIMARY_MODEL}" in env_path.read_text()

    def test_missing_env_file_is_created(self, harness, tmp_path):
        fresh = tmp_path / "new" / ".env"
        fresh.parent.mkdir()
        assert harness({"set": PRIMARY_MODEL}, env=fresh) == 0
        assert fresh.read_text() == f"OLLAMA_MODEL={PRIMARY_MODEL}\n"

    def test_a_shell_variable_that_overrides_is_reported(self, harness, env_path):
        code = harness(
            {"set": PRIMARY_MODEL},
            shell_env={"OLLAMA_MODEL": SECONDARY_MODEL},
            verify=lambda: SECONDARY_MODEL,
        )
        assert code == 1
        text = "\n".join(harness.said)
        assert "WARNING" in text and "unset OLLAMA_MODEL" in text

    def test_an_unverifiable_setting_is_reported_but_not_fatal(self, harness, env_path):
        assert harness({"set": PRIMARY_MODEL}, verify=lambda: None) == 0
        assert any("Could not verify" in line for line in harness.said)

    def test_the_source_of_the_current_model_is_shown(self, harness, env_path):
        env_path.write_text(f"OLLAMA_MODEL={PRIMARY_MODEL}\n")
        harness({"list": True})
        assert any(".env file" in line for line in harness.said)
        harness.said.clear()
        harness({"list": True}, shell_env={"OLLAMA_MODEL": SECONDARY_MODEL})
        assert any("shell variable OLLAMA_MODEL" in line for line in harness.said)
