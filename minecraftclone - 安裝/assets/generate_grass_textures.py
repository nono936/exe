from PIL import Image
from pathlib import Path

# === 取得 generate_grass_textures.py 所在資料夾 ===
BASE = Path(__file__).resolve().parent

# === 輸入檔案（使用絕對路徑） ===
GRASS_TOP_VIEW = BASE / "grass_topview.png"
GRASS_SIDE_TOP = BASE / "grass_side_top.png"
DIRT = BASE / "dirt.png"

# === 輸出檔案 ===
OUT_TOP = BASE / "grass_top.png"
OUT_SIDE = BASE / "grass_side.png"
OUT_BOTTOM = BASE / "grass_bottom.png"

def load_img(path):
    print("Loading:", path)
    img = Image.open(path).convert("RGBA")
    return img

def generate_textures():
    grass_top = load_img(GRASS_TOP_VIEW)
    grass_side_top = load_img(GRASS_SIDE_TOP)
    dirt = load_img(DIRT)

    size = grass_top.size[0]

    # 產生 bottom（泥土）
    dirt.save(OUT_BOTTOM)

    # 產生 top（正上方草地）
    grass_top.save(OUT_TOP)

    # ---- 產生 side（上草下泥） ----
    side = Image.new("RGBA", (size, size))
    upper_h = size // 2
    lower_h = size - upper_h

    grass_side_crop = grass_side_top.resize((size, upper_h), Image.NEAREST)
    dirt_crop = dirt.resize((size, lower_h), Image.NEAREST)

    side.paste(grass_side_crop, (0, 0))
    side.paste(dirt_crop, (0, upper_h))

    side.save(OUT_SIDE)

    print("✔ 完成！輸出：")
    print(" -", OUT_TOP)
    print(" -", OUT_SIDE)
    print(" -", OUT_BOTTOM)


if __name__ == "__main__":
    generate_textures()
