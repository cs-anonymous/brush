"""Exercise the standalone editor, including saved parameters and the 4x raster."""

import base64
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from splat_view import dest, keys


def panels(page):
    """Render the same region from the original, edited and muted parameters."""
    font = ImageFont.truetype("NotoSansCJK-Medium.ttc", 26, index=2)

    def board(name, titles, images, rows):
        w, h = images[0].size
        out = Image.new("RGB", (2 * w + 6, (h + 58) * rows - 6), "#dce5e8")
        draw = ImageDraw.Draw(out)
        for i, (title, img) in enumerate(zip(titles, images, strict=True)):
            x, y = i % 2 * (w + 6), i // 2 * (h + 58)
            draw.rectangle(
                (x, y, x + w - 1, y + 51), fill="#007665" if i == 1 else "#203645"
            )
            draw.text((x + 20, y + 5), title, font=font, fill="white")
            out.paste(img, (x, y + 52))
        out.save(dest / name)

    muted = []
    for key in ["ink", "white"]:
        encoded = page.evaluate(
            """key=>{
            const tmp=document.createElement('canvas')
            tmp.width=800;tmp.height=460
            renderGS(tmp,false,450,520,4,st.base.filter(c=>c.id!==st[key]))
            return tmp.toDataURL().split(',')[1]
        }""",
            key,
        )
        from io import BytesIO

        muted.append(Image.open(BytesIO(base64.b64decode(encoded))))
    raw = Image.open(dest / "8755417-4x.png").crop((1400, 1850, 2200, 2310))
    board(
        "edit-comparison.png",
        ["原版 · 眼睑局部", "上移 #36 的末端控制点", "隐藏深色笔 #36", "隐藏白笔 #194"],
        [raw, Image.open(dest / "edit-36.png"), *muted],
        2,
    )
    board(
        "zoom-comparison.png",
        ["原图渲染后 · 双线性放大 8×", "曲线参数 · 直接重绘 8×"],
        [
            Image.open(dest / ("8755417-" + name + "8.png")).crop((192, 304, 832, 720))
            for name in ["linear", "eye"]
        ],
        1,
    )


def check(page):
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto((dest / "edit.html").as_uri())

    def wait():
        page.wait_for_function("!frame && !pending && c.width>0")

    def click(name):
        page.click("#" + name)
        wait()

    def save(key):
        with page.expect_download(timeout=30000) as dl:
            click(key)
        return dl.value.path()

    def capture():
        return page.evaluate("c.toDataURL()")

    def drag(dx, dy):
        x, y = page.evaluate(
            "()=>{const b=o.getBoundingClientRect(),[a,d]=point(9);return [b.x+a,b.y+d]}"
        )
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx, y + dy, steps=3)
        page.mouse.up()
        wait()

    wait()
    page.screenshot(path=dest / "editor.png")
    for k in keys:
        page.select_option("#art", k)
        wait()
        first = capture()
        for name in ("white", "ink"):
            click(name)
            click("hide")
            assert capture() != first
            click("undo")
            assert capture() == first
        click("slim")
        assert page.evaluate("mode==='slim'")
        assert save("compact").read_bytes() == (dest / f"{k}-compact.bgs").read_bytes()
        click("slim")
        assert save("save").read_bytes() == (dest / f"{k}.bin").read_bytes()
        assert save("pack").read_bytes() == (dest / f"{k}-packed.bgs").read_bytes()
        click("clean")
        assert save("save").read_bytes() == (dest / f"{k}-clean.bin").read_bytes()
        cleaned = capture()
        assert cleaned != first
        click("before")
        assert capture() == first
        click("before")
        assert capture() == cleaned
        print("verified", k, flush=True)
    page.select_option("#art", keys[0])
    click("ink")
    first = capture()
    before = page.evaluate("Array.from(st.P)")
    page.select_option("#part", "2")
    drag(12, -36)
    after = page.evaluate("Array.from(st.P)")
    delta = np.flatnonzero(np.array(after) != before)
    assert list(delta) == [36 * 28 + 18, 36 * 28 + 19], delta
    click("handles")
    page.screenshot(path=dest / "edited.png")
    png = page.evaluate("""()=>{
        const h=document.createElement("canvas");h.width=800;h.height=460
        renderGS(h,false,450,520,4,st.live)
        return h.toDataURL().split(",")[1]
    }""")
    (dest / "edit-36.png").write_bytes(base64.b64decode(png))
    assert capture() != first
    click("before")
    assert capture() == first and page.evaluate("mode==='before'")
    click("undo")
    assert page.evaluate("Array.from(st.P)") == before
    page.select_option("#part", "-1")
    click("move")
    drag(18, 9)
    assert np.count_nonzero(np.array(page.evaluate("Array.from(st.P)")) != before) == 20
    click("undo")
    click("move")
    click("eight")
    click("eye")
    click("white")
    click("handles")
    x, y = page.evaluate(
        "()=>{const b=o.getBoundingClientRect(),[a,d]=point(9);return [b.x+a,b.y+d]}"
    )
    page.mouse.click(x, y)
    wait()
    assert page.evaluate("el('handles').checked")
    click("ink")
    page.fill("#sigma", "4.5")
    assert page.evaluate("sel()[26]===4.5")
    click("undo")
    assert page.evaluate("Array.from(st.P)") == before
    page.fill("#a1", "0.3")
    assert page.evaluate("Math.abs(sel()[24]-.3)<1e-6")
    click("undo")
    page.fill("#color", "#007f67")
    assert page.evaluate("sel()[20]===0 && sel()[21]>.49")
    click("undo")
    png = save("png")
    assert np.array_equal(
        cv2.imread(str(png)), cv2.imread(str(dest / "8755417-4x.png"))
    )
    click("hide")
    for key, ext in [("save", "bin"), ("pack", "bgs")]:
        page.select_option("#art", keys[0])
        file = save(key)
        page.set_input_files(
            "#open",
            {
                "name": "reload." + ext,
                "mimeType": "application/octet-stream",
                "buffer": file.read_bytes(),
            },
        )
        page.wait_for_function("st.key.startsWith('local-')")
        assert page.evaluate("st.P[36*28+25]===0")
        assert save(key).read_bytes() == file.read_bytes()
    page.select_option("#art", keys[0])
    panels(page)
    page.set_viewport_size({"width": 390, "height": 840})
    page.select_option("#art", keys[0])
    click("eye")
    assert page.evaluate("document.documentElement.scrollWidth===390")
    assert not errors, errors
    print("Editor checks passed")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        check(browser.new_page(viewport={"width": 1280, "height": 800}))
        browser.close()
