"""Independent browser verification for the data-driven difficulty curves."""
from collections import Counter
import json
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

ORIGIN = "http://127.0.0.1:8766/"
GAME_PATH = urllib.parse.quote("Saltline.html")
SEED = 4207

EXPECTED = {
    "classic": {
        "gull": 10,
        "gull:support": 2,
        "hound": 6,
        "hound:shield": 4,
    },
    "hardened": {
        "gull": 13,
        "gull:support": 2,
        "hound": 9,
        "hound:shield": 4,
    },
}

PROBE = """() => {
  const G = window.__G;
  for (let i = 0; i < 3; i++) G.game.debugCut();
  const button = document.querySelector('[data-act="difficulty"]');
  return {
    ready: window.__ready === true,
    difficulty: G.game.run.difficulty,
    queue: G.game.run.queue.map((item) => ({
      type: item.type,
      shield: !!(item.opts && item.opts.shield),
      support: !!(item.opts && item.opts.support)
    })),
    button: button ? {
      exists: true,
      ariaPressed: button.getAttribute('aria-pressed'),
      text: (button.querySelector('span') || {}).textContent || ''
    } : { exists: false },
    errors: (window.__errors || []).slice()
  };
}"""


def aggregate(queue):
    counts = Counter()
    for item in queue:
        key = item.get("type", "")
        if item.get("shield"):
            key += ":shield"
        elif item.get("support"):
            key += ":support"
        counts[key] += 1
    return dict(sorted(counts.items()))


def main():
    failures = []
    cases = {}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=[
                    "--use-gl=swiftshader",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                    "--disable-gpu-sandbox",
                ],
            )
            try:
                for difficulty in ("classic", "hardened"):
                    url = f"{ORIGIN}{GAME_PATH}?autostart=1&seed={SEED}&difficulty={difficulty}"
                    context = browser.new_context(viewport={"width": 1280, "height": 720})
                    try:
                        page = context.new_page()
                        page.goto(url, wait_until="load", timeout=120000)
                        page.wait_for_function("window.__ready === true", timeout=120000)
                        probe = page.evaluate(PROBE)
                        actual = aggregate(probe.get("queue", []))
                        expected_aria = "true" if difficulty == "hardened" else "false"
                        case = {
                            "url": url,
                            "ready": probe.get("ready"),
                            "difficulty": probe.get("difficulty"),
                            "queueLength": len(probe.get("queue", [])),
                            "aggregate": actual,
                            "button": probe.get("button"),
                            "errors": probe.get("errors"),
                        }
                        cases[difficulty] = case

                        if case["ready"] is not True:
                            failures.append(f"{difficulty}: __ready was not true")
                        if case["difficulty"] != difficulty:
                            failures.append(
                                f"{difficulty}: run.difficulty was {case['difficulty']!r}"
                            )
                        if actual != EXPECTED[difficulty]:
                            failures.append(
                                f"{difficulty}: aggregate mismatch: expected {EXPECTED[difficulty]}, got {actual}"
                            )
                        button = case["button"] or {}
                        if button.get("exists") is not True:
                            failures.append(f"{difficulty}: difficulty button missing")
                        if button.get("ariaPressed") != expected_aria:
                            failures.append(
                                f"{difficulty}: aria-pressed expected {expected_aria!r}, got {button.get('ariaPressed')!r}"
                            )
                        if case["errors"]:
                            failures.append(f"{difficulty}: __errors not empty: {case['errors']}")
                    except Exception as exc:
                        failures.append(f"{difficulty}: {type(exc).__name__}: {exc}")
                        cases.setdefault(difficulty, {"url": url, "exception": str(exc)})
                    finally:
                        context.close()
            finally:
                browser.close()
    except Exception as exc:
        failures.append(f"browser setup: {type(exc).__name__}: {exc}")

    snapshot = {"seed": SEED, "passed": not failures, "cases": cases}
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
