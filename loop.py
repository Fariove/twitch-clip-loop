import asyncio
import os
import random
import re
from playwright.async_api import async_playwright


def parse_clips(raw: str) -> list[str]:
    """Режем по любым пробелам/переносам/табам.
    Одна ссылка на строку ИЛИ через пробел — оба формата работают."""
    seen, clips = set(), []
    for token in re.split(r"\s+", raw.strip()):
        url = token.strip()
        if not url or url.startswith("#"):
            continue
        if url in seen:
            continue
        seen.add(url)
        clips.append(url)
    return clips


async def wait_for_playback(page, timeout_s: float = 12.0) -> bool:
    """Ждём, пока на странице реально заиграет <video>. True = заиграло."""
    try:
        await page.wait_for_function(
            """() => {
                const v = document.querySelector('video');
                return v && !v.paused && v.currentTime > 0.2;
            }""",
            timeout=int(timeout_s * 1000),
        )
        return True
    except Exception:
        return False


async def main():
    raw = os.environ["CLIPS"]
    duration = float(os.environ.get("DURATION_MIN", "10")) * 60
    interval = float(os.environ.get("INTERVAL_SEC", "3"))
    order = os.environ.get("ORDER", "sequential").lower()

    clips = parse_clips(raw)
    if not clips:
        raise SystemExit("No valid clip URLs provided.")
    print(f"Loaded {len(clips)} clip(s). Order: {order}, interval={interval}s")
    for idx, c in enumerate(clips, 1):
        print(f"  clip {idx}: {c}")

    if order == "shuffle" and len(clips) > 1:
        random.shuffle(clips)
        print("Shuffled order:", clips)

    loop = asyncio.get_event_loop()
    end = loop.time() + duration

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 720},
        )
        page = await context.new_page()

        i = 0
        started_total = 0
        while loop.time() < end:
            if order == "shuffle" and i > 0 and i % len(clips) == 0:
                random.shuffle(clips)

            url = clips[i % len(clips)]
            t0 = loop.time()
            started = False

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                started = await wait_for_playback(page, timeout_s=12.0)
            except Exception as e:
                print(f"[warn] goto failed for {url}: {e}")

            load_elapsed = loop.time() - t0

            # Интервал считаем ТОЛЬКО если видео реально заиграло
            if started:
                started_total += 1
                remaining = end - loop.time()
                await asyncio.sleep(max(0.0, min(interval, remaining)))

            print(
                f"[{i}] {url} | load {load_elapsed:.1f}s | "
                f"started={started} | clip {i % len(clips) + 1}/{len(clips)}"
            )
            i += 1

        await browser.close()
        print(f"Done. Switches: {i}, started: {started_total}, cycles: {i / len(clips):.1f}")


asyncio.run(main())
