import asyncio
import os
import random
from playwright.async_api import async_playwright


def parse_clips(raw: str) -> list[str]:
    """Одна ссылка на строку. Пустые строки и дубликаты отбрасываются."""
    seen, clips = set(), []
    for line in raw.splitlines():
        url = line.strip()
        if not url or url.startswith("#"):
            continue
        if url in seen:
            continue
        seen.add(url)
        clips.append(url)
    return clips


async def main():
    raw = os.environ["CLIPS"]
    duration = float(os.environ.get("DURATION_MIN", "10")) * 60
    interval = float(os.environ.get("INTERVAL_SEC", "15"))
    order = os.environ.get("ORDER", "sequential").lower()

    clips = parse_clips(raw)
    if not clips:
        raise SystemExit("No valid clip URLs provided.")
    print(f"Loaded {len(clips)} clip(s). Order: {order}")

    # Готовим последовательность на один цикл
    if order == "shuffle" and len(clips) > 1:
        random.shuffle(clips)
        print("Shuffled order:", clips)

    loop = asyncio.get_event_loop()
    end = loop.time() + duration

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1280, "height": 720},
        )
        page = await context.new_page()

        i = 0
        while loop.time() < end:
            # Берём по кругу; если order=shuffle, каждый круг — новая перестановка
            if order == "shuffle" and i > 0 and i % len(clips) == 0:
                random.shuffle(clips)

            url = clips[i % len(clips)]
            remaining = end - loop.time()
            slot = min(interval, remaining)

            t0 = loop.time()
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception as e:
                print(f"[warn] goto failed for {url}: {e}")

            elapsed = loop.time() - t0
            await asyncio.sleep(max(0.0, slot - elapsed))
            print(f"[{i}] {url} | load {elapsed:.1f}s | clip {i % len(clips) + 1}/{len(clips)}")
            i += 1

        await browser.close()
        print(f"Done. Total switches: {i}, cycles: {i / len(clips):.1f}")

asyncio.run(main())
