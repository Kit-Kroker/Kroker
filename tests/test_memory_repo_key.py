"""030 T008 (RED): the repository key (data-model section 2).

The key is the first 12 hex characters of the SHA-256 of the cleaned address.
Cleaning removes the user and password, a trailing '/' and a trailing '.git',
and lower-cases the host. A local path (no scheme) is only stripped of a
trailing '/' and '.git'; its case is kept. An empty or missing address gives
no key. The module does not exist yet, so the import below is the red state.
"""

import re

from sdlc.memory.repo_key import repo_key

_KEY_SHAPE = re.compile(r"^[0-9a-f]{12}$")


def test_user_and_password_do_not_change_the_key():
    with_credentials = repo_key("https://user:pass@GitHub.com/me/repo")
    plain = repo_key("https://GitHub.com/me/repo")
    assert with_credentials is not None
    assert with_credentials == plain


def test_trailing_slash_and_dot_git_do_not_change_the_key():
    bare = repo_key("https://host/me/repo")
    assert repo_key("https://host/me/repo/") == bare
    assert repo_key("https://host/me/repo.git") == bare


def test_host_case_does_not_change_the_key():
    assert repo_key("https://GitHub.com/me/repo") == repo_key("https://github.com/me/repo")


def test_two_different_paths_give_two_different_keys():
    assert repo_key("https://host/me/alpha") != repo_key("https://host/me/beta")


def test_empty_and_missing_addresses_give_no_key():
    assert repo_key("") is None
    assert repo_key(None) is None


def test_the_key_is_twelve_lowercase_hex_characters():
    key = repo_key("https://host/me/repo")
    assert key is not None
    assert _KEY_SHAPE.match(key), key


def test_local_path_loses_only_a_trailing_slash_or_dot_git_and_keeps_its_case():
    assert repo_key("/repos/MyProj/") == repo_key("/repos/MyProj")
    assert repo_key("/repos/MyProj.git") == repo_key("/repos/MyProj")
    assert repo_key("/repos/MyProj") != repo_key("/repos/myproj")
