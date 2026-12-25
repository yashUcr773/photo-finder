import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml
from PIL import Image

from photos_finder.database.db import Database
from photos_finder.reports.generator import generate_html, generate_markdown
from tests.helpers.cli import CliEnv
from tests.helpers.db_seed import count, matched_paths, query
from tests.helpers.html_tools import counter_value, parse_page, squash
from tests.helpers.media import copy_file
from tests.helpers.scan_env import ScanEnv
from tests.helpers.web import md_matches


@dataclass
class Pipeline:
    env: ScanEnv
    config_path: Path
    expected: set[str]
    cli: CliEnv


def configure(config_path: Path, env: ScanEnv) -> None:
    """Point the generated default config at the tmp_path environment."""
    data = yaml.safe_load(config_path.read_text())
    config = env.config
    data["reference_path"] = str(config.reference_path)
    data["scan_paths"] = [str(p) for p in config.scan_paths]
    data["output_dir"] = str(config.output_dir)
    data["database_path"] = str(config.database_path)
    data["skip_network_mounts"] = False
    data["checkpoint"]["every_files"] = 1
    config_path.write_text(yaml.safe_dump(data))


def run_pipeline(env: ScanEnv, cli: CliEnv) -> Path:
    config_path = env.base / "pipeline-config.yaml"
    result = cli.invoke(["init-config", str(config_path)])
    assert result.exit_code == 0, result.output
    configure(config_path, env)
    for command in ("scan", "report"):
        result = cli.run(command, config_path)
        assert result.exit_code == 0, f"{command}: {result.output}"
    return config_path


@pytest.fixture
def pipeline(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> Pipeline:
    env = make_scan_env(
        images={
            "me1.jpg": "me",
            "me2.png": "me",
            "twin_a.jpg": "me",
            "other.jpg": "other",
            "other2.jpg": "other2",
            "blank.jpg": "none",
        },
        videos={"clip.avi": "me"},
    )
    copy_file(env.path("twin_a.jpg"), env.root / "twin_b.jpg")
    config_path = run_pipeline(env, cli_env)
    names = ("me1.jpg", "me2.png", "twin_a.jpg", "twin_b.jpg", "clip.avi")
    expected = {str(env.root / name) for name in names}
    return Pipeline(env, config_path, expected, cli_env)


def test_tc59_init_scan_report_pipeline(pipeline: Pipeline) -> None:
    config = pipeline.env.config
    matched = matched_paths(config)

    assert matched == pipeline.expected
    for name in ("other.jpg", "other2.jpg", "blank.jpg"):
        assert str(pipeline.env.root / name) not in matched
    markdown = (config.reports_dir / "results.md").read_text(encoding="utf-8")
    html = (config.reports_dir / "results.html").read_text(encoding="utf-8")
    listed_md = set(re.findall(r"\(file://(.*?)\)", md_matches(markdown)))
    assert listed_md == pipeline.expected
    assert set(parse_page(html).card_paths()) == {path.lower() for path in pipeline.expected}


def test_tc60a_stats_agree_with_the_database(pipeline: Pipeline) -> None:
    result = pipeline.cli.run("stats", pipeline.config_path)

    with Database(pipeline.env.config.database_path) as db:
        stats = db.stats()
    assert result.exit_code == 0, result.output
    assert f"'media_total':{stats['media_total']}" in squash(result.output)
    assert f"'matches_total':{stats['matches_total']}" in squash(result.output)
    assert stats["media_total"] == 8


def test_tc60b_verify_reports_ok(pipeline: Pipeline) -> None:
    result = pipeline.cli.run("verify", pipeline.config_path)

    assert result.exit_code == 0, result.output
    assert "verifyok" in squash(result.output)


def test_tc60c_find_lists_exactly_the_matched_paths(pipeline: Pipeline) -> None:
    result = pipeline.cli.run("find", pipeline.config_path, "--limit", "1000")

    assert result.exit_code == 0, result.output
    output = squash(result.output)
    for path in pipeline.expected:
        assert squash(path) in output
    for name in ("other.jpg", "other2.jpg", "blank.jpg"):
        assert name not in result.output


def test_tc60d_duplicates_reports_the_identical_pair_as_one_group(pipeline: Pipeline) -> None:
    result = pipeline.cli.run("duplicates", pipeline.config_path)

    output = squash(result.output)
    assert result.exit_code == 0, result.output
    assert output.count("count=") == 1
    assert "count=2" in output
    root = pipeline.env.root
    assert squash(str(root / "twin_a.jpg")) in output
    assert squash(str(root / "twin_b.jpg")) in output


def test_tc60e_reclassify_noise_leaves_matched_rows_alone(pipeline: Pipeline) -> None:
    config = pipeline.env.config
    sql = "SELECT path, scan_status, error FROM media ORDER BY path"
    before = [tuple(row) for row in query(config, sql)]

    result = pipeline.cli.run("reclassify-noise", pipeline.config_path)

    assert result.exit_code == 0, result.output
    assert "Reclassified0failedrows" in squash(result.output)
    assert [tuple(row) for row in query(config, sql)] == before


def test_tc61_console_entry_point_lists_the_commands(cli_env: CliEnv) -> None:
    result = cli_env.invoke(["--help"])

    assert result.exit_code == 0, result.output
    for command in ("scan", "resume", "report", "web"):
        assert re.search(rf"\b{command}\b", result.output), command


def test_tc62_threshold_edges(make_scan_env: Callable[..., ScanEnv]) -> None:
    env = make_scan_env(
        images={
            "inside.jpg": "me_inside",
            "outside.jpg": "me_outside",
            "other.jpg": "other",
            "none.jpg": "none",
        }
    )

    env.scan()

    assert matched_paths(env.config) == {str(env.path("inside.jpg"))}


def test_tc63_empty_scan_root_gives_empty_but_valid_output(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> None:
    env = make_scan_env(images={})
    config_path = env.write_config()

    results = {
        command: cli_env.run(command, config_path)
        for command in ("scan", "report", "stats", "find", "duplicates")
    }

    for command, result in results.items():
        assert result.exit_code == 0, f"{command}: {result.output}"
    assert "'media_total':0" in squash(results["stats"].output)
    assert "'matches_total':0" in squash(results["stats"].output)
    assert results["find"].output.strip() == ""
    assert results["duplicates"].output.strip() == ""
    markdown = (env.config.reports_dir / "results.md").read_text(encoding="utf-8")
    html = (env.config.reports_dir / "results.html").read_text(encoding="utf-8")
    assert "file://" not in md_matches(markdown)
    assert parse_page(html).cards() == []
    assert count(env.config, "matches") == 0


def test_tc64_duplicates_only_know_matched_media(
    make_scan_env: Callable[..., ScanEnv], fake_engine_default: Any, cli_env: CliEnv
) -> None:
    env = make_scan_env(images={"twin_a.jpg": "me", "stranger_a.jpg": "other"})
    copy_file(env.path("twin_a.jpg"), env.root / "twin_b.jpg")
    copy_file(env.path("stranger_a.jpg"), env.root / "stranger_b.jpg")
    with Image.open(env.path("twin_a.jpg")) as image:
        image.save(env.root / "reencoded.jpg", quality=60)
    config_path = env.write_config()
    assert cli_env.run("scan", config_path).exit_code == 0

    result = cli_env.run("duplicates", config_path)

    output = squash(result.output)
    assert result.exit_code == 0, result.output
    assert output.count("count=") == 1
    assert squash(str(env.root / "twin_a.jpg")) in output
    assert squash(str(env.root / "twin_b.jpg")) in output
    assert "reencoded" not in output
    assert "stranger" not in output
    assert counter_value(result.output, "count") == 2


def test_tc65_two_environments_give_identical_results(
    make_scan_env: Callable[..., ScanEnv], tmp_path: Path
) -> None:
    outcomes = []
    for name in ("one", "two"):
        base = tmp_path / name
        env = make_scan_env(
            base=base,
            images={"a.jpg": "me", "b.jpg": "other", "c.jpg": ["me", "me"], "d.jpg": "none"},
            videos={"clip.avi": "me"},
        )
        counters = env.scan()
        generate_markdown(env.config)
        html = generate_html(env.config).read_text(encoding="utf-8")
        matched = sorted(Path(p).relative_to(base).as_posix() for p in matched_paths(env.config))
        listed = sorted(
            Path(p).relative_to(str(base).lower()).as_posix()
            for p in set(parse_page(html).card_paths())
        )
        outcomes.append((counters, matched, listed))

    assert outcomes[0] == outcomes[1]
    assert outcomes[0][1] == ["photos/a.jpg", "photos/c.jpg", "photos/clip.avi"]
    assert outcomes[0][2] == outcomes[0][1]
