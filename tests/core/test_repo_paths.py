from pathlib import Path

import pytest

from eai.repo_paths import find_repo_root


def make_repo(tmp_path):
    (tmp_path / "src" / "eai").mkdir(parents=True)
    return tmp_path


def test_finds_the_root_from_a_file_deep_inside_the_repo(tmp_path):
    root = make_repo(tmp_path)
    deep = root / "src" / "eai" / "scripts" / "tool.py"
    deep.parent.mkdir(parents=True)
    deep.write_text("")

    assert find_repo_root(deep) == root.resolve()


def test_finds_the_root_when_start_is_the_root_itself(tmp_path):
    root = make_repo(tmp_path)

    assert find_repo_root(root) == root.resolve()


def test_finds_the_nearest_root_when_roots_are_nested(tmp_path):
    outer = make_repo(tmp_path)
    inner = make_repo(outer / "vendor" / "copy")

    assert find_repo_root(inner / "src" / "eai" / "x.py") == inner.resolve()


def test_follows_a_symlink_to_the_real_location(tmp_path):
    root = make_repo(tmp_path / "repo")
    target = root / "src" / "eai" / "module.py"
    target.write_text("")
    link = tmp_path / "elsewhere" / "link.py"
    link.parent.mkdir()
    link.symlink_to(target)

    assert find_repo_root(link) == root.resolve()


def test_raises_a_clear_error_when_no_folder_contains_src_eai(tmp_path):
    (tmp_path / "src" / "other").mkdir(parents=True)
    start = tmp_path / "src" / "other" / "module.py"

    with pytest.raises(RuntimeError, match="src/eai"):
        find_repo_root(start)


def test_the_real_repo_root_is_found_from_this_package():
    import eai.repo_paths

    root = find_repo_root(Path(eai.repo_paths.__file__))

    assert (root / "src" / "eai" / "repo_paths.py").is_file()
