from activetrace_lite.classifier import classify_activity, classify_domain, matches_exclusion

RULES = {
    "工作": ["code.exe", "jira.company.com"],
    "学习": ["github.com", "anki.exe"],
    "娱乐": ["youtube.com", "steam.exe"],
}


def test_app_process_is_classified() -> None:
    assert classify_activity("Code.exe", "main.py - Visual Studio Code", None, RULES) == "工作"


def test_domain_is_classified() -> None:
    assert classify_activity("chrome.exe", "GitHub", "github.com", RULES) == "学习"
    assert classify_domain("youtube.com", RULES) == "娱乐"


def test_window_title_can_match_rules() -> None:
    assert classify_activity("chrome.exe", "jira.company.com", None, RULES) == "工作"


def test_unknown_activity_is_uncategorized() -> None:
    assert classify_activity("notepad.exe", "untitled", None, RULES) == "未分类"


def test_no_matching_signals_returns_none() -> None:
    assert classify_activity(None, None, None, RULES) is None


def test_exclusion_matches_app_title_or_domain() -> None:
    patterns = ["1password.exe", "bank.com", "private note"]
    assert matches_exclusion("1Password.exe", "Vault", None, patterns)
    assert matches_exclusion("chrome.exe", "Bank", "bank.com", patterns)
    assert matches_exclusion("notepad.exe", "Private Note", None, patterns)
    assert not matches_exclusion("code.exe", "main.py", None, patterns)
