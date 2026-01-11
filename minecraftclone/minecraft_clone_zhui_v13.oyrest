
# -*- coding: utf-8 -*-
"""
Ursina Minecraft Clone — ZH-UI Friendly v13
- 中文介面（若找到 assets/font/NotoSansTC-Regular.ttf 就套用）
- 5 個存檔槽：F1~F5 存檔；F6~F10 讀檔（對應槽 1~5）
- 更多方塊種類（1~7 選擇）：草地、石頭、磚塊、木頭、沙子、玻璃、水
  * 若對應貼圖不存在，使用顏色作為後備材質（玻璃/水含透明度）
- 其餘沿用 v12：左鍵破壞、右鍵放置、滾輪/數字鍵切換、G 自動生成、H 光照、J 亮度
"""
from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import basic_lighting_shader
from pathlib import Path
import json, noise, time, os

BASE_DIR = Path(__file__).resolve().parent
application.asset_folder = BASE_DIR
ASSETS_DIR = BASE_DIR / 'assets'
FONT_PATH = ASSETS_DIR / 'font' / 'NotoSansTC-Regular.ttf'

SAVES_DIR = BASE_DIR / 'saves'
SAVES_DIR.mkdir(exist_ok=True)

print('[v13] base_dir =', BASE_DIR)

# ---- Font (Chinese UI) ----
if FONT_PATH.exists() and FONT_PATH.stat().st_size > 0:
    Text.default_font = FONT_PATH.as_posix()
    print('[v13] 使用中文字型：', FONT_PATH)
else:
    print('[v13] 找不到中文字型，UI 將顯示英文字體（避免方框）。')

# ---- Textures (string paths) + graceful fallback ----
def tex_if_exists(relpath: str):
    p = BASE_DIR / relpath
    return relpath if p.exists() and p.stat().st_size > 0 else None

BLOCK_TEXTURES = {
    'grass': tex_if_exists('assets/grass_block.png'),
    'stone': tex_if_exists('assets/stone_block.png'),
    'brick': tex_if_exists('assets/brick_block.png'),
    'wood' : tex_if_exists('assets/wood.png'),
    'sand' : tex_if_exists('assets/sand.png'),
    'glass': tex_if_exists('assets/glass.png'),
    'water': tex_if_exists('assets/water.png'),
}

# Fallback colors (used when texture missing)
FALLBACK_COLORS = {
    'grass': color.rgb(100, 180, 100),
    'stone': color.rgb(130, 130, 130),
    'brick': color.rgb(180, 70, 60),
    'wood' : color.rgb(140, 100, 60),
    'sand' : color.rgb(220, 210, 160),
    'glass': color.rgba(200, 220, 255, 100),  # 半透明
    'water': color.rgba(80, 120, 255, 140),   # 半透明
}

BLOCK_ORDER = ['grass','stone','brick','wood','sand','glass','water']  # 數字鍵 1..7

# ---- World / generation ----
CHUNK_SIZE = 16
_use_shader = False

def biome_height(x, z):
    m = noise.pnoise2(x*0.03, z*0.03, octaves=3)
    e = noise.pnoise2(x*0.1, z*0.1, octaves=4)
    if m<0.3: t='stone'; h=e*2+5
    elif m<0.6: t='grass'; h=e*3+8
    else: t='brick'; h=e*4+10
    return int(h), t

class Voxel(Entity):
    def __init__(self, position=(0,0,0), kind='grass'):
        tex = BLOCK_TEXTURES.get(kind)
        clr = color.white if tex else FALLBACK_COLORS.get(kind, color.white)
        super().__init__(
            parent=scene,
            position=position,
            model='cube',
            origin_y=0.5,
            texture=tex,
            shader=(basic_lighting_shader if _use_shader else None),
            color=clr,
            collider='box',
            scale=1
        )
        # 調整半透明材質的渲染（避免深度寫入導致看穿問題）
        if kind in ('glass','water'):
            self.alpha = clr[3] / 255 if tex is None else 0.6
            self.double_sided = True
        self.kind = kind
        self.is_voxel = True

class Chunk(Entity):
    def __init__(self, world, position):
        super().__init__()
        self.world = world; self.position = position
        self.generate()
    def generate(self):
        for x in range(CHUNK_SIZE):
            for z in range(CHUNK_SIZE):
                wx, wz = int(self.position.x+x), int(self.position.z+z)
                h, t = biome_height(wx, wz)
                for y in range(h):
                    Voxel(position=Vec3(wx,y,wz), kind=t)

class World(Entity):
    def __init__(self, player, dev=True):
        super().__init__()
        self.chunks = {}; self.player = player
        self.load_radius = 1 if dev else 0
        self.current_kind_index = 0
        self.autogen_enabled = True
    @property
    def current_kind(self):
        return BLOCK_ORDER[self.current_kind_index]
    def cycle_kind(self, step):
        self.current_kind_index = (self.current_kind_index + step) % len(BLOCK_ORDER)
    def set_kind_by_number(self, n):
        if 1 <= n <= len(BLOCK_ORDER):
            self.current_kind_index = n-1
    def update_chunks(self):
        if not self.autogen_enabled:
            return
        cx, cz = int(self.player.x)//CHUNK_SIZE, int(self.player.z)//CHUNK_SIZE
        for x in range(cx-self.load_radius, cx+self.load_radius+1):
            for z in range(cz-self.load_radius, cz+self.load_radius+1):
                k=(x,z)
                if k not in self.chunks:
                    self.chunks[k] = Chunk(self, Vec3(x*CHUNK_SIZE,0,z*CHUNK_SIZE))

# ---- Scene ----
app = Ursina()

sun = DirectionalLight(); sun.look_at(Vec3(2,-3,-2)); sun.color=color.rgb(255,240,220)
sky = Sky(); sky.color=color.rgb(135,206,235)
ambient = AmbientLight(); ambient.color=color.rgba(200,200,200,160)

# 大地板（安全地面）
ground_tex = BLOCK_TEXTURES['grass'] or 'assets/grass_block.png'
ground_col = color.white if BLOCK_TEXTURES['grass'] else FALLBACK_COLORS['grass']
ground = Entity(model='quad', rotation_x=-90, scale=256, y=0, texture=ground_tex,
                color=ground_col, collider='box')

player = FirstPersonController()
player.gravity = 0.5
player.cursor.visible = False
player.position = Vec3(0, 20, 0)

world = World(player, dev=True)
window.fps_counter.enabled=True

# ---- UI（中文） ----
hud_title = Text(text='當前方塊：草地', position=(-0.5, 0.45), scale=2, parent=camera.ui)
hud_help  = Text(
    text='1草 2石 3磚 4木 5沙 6玻璃 7水｜滑鼠左：破壞 右：放置｜F1~F5存檔 F6~F10讀檔｜G生成 H光照 J亮度',
    position=(-0.5,0.40), scale=1.05, parent=camera.ui
)
toast = Text(text='', origin=(0,0), position=(0, -0.43), parent=camera.ui, scale=1.2, color=color.azure)

def show_toast(msg, seconds=1.5):
    toast.text = msg
    def _clear():
        toast.text = ''
    invoke(_clear, delay=seconds)

def refresh_hud():
    names = {
        'grass':'草地','stone':'石頭','brick':'磚塊','wood':'木頭','sand':'沙子','glass':'玻璃','water':'水'
    }
    hud_title.text = f'當前方塊：{names.get(world.current_kind, world.current_kind)}'

refresh_hud()

# ---- Save / Load helpers ----
def slot_path(slot:int) -> Path:
    return SAVES_DIR / f'world_slot{slot}.json'

def get_all_voxels():
    return [e for e in scene.entities if getattr(e, 'is_voxel', False)]

def save_to_slot(slot:int):
    voxels = get_all_voxels()
    data = {
        'version': 2,
        'time': time.time(),
        'slot': slot,
        'voxels': [{'x': float(v.x), 'y': float(v.y), 'z': float(v.z), 'kind': v.kind} for v in voxels]
    }
    path = slot_path(slot)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    show_toast(f'已存到槽 {slot}（{len(voxels)} 塊）')

def clear_voxels():
    for e in get_all_voxels():
        destroy(e)
    world.chunks.clear()

def load_from_slot(slot:int):
    path = slot_path(slot)
    if not path.exists():
        show_toast(f'槽 {slot} 尚無存檔'); return
    try:
        data = json.loads(path.read_text('utf-8'))
    except Exception as e:
        show_toast(f'讀檔錯誤：{e}'); return

    clear_voxels()
    vox = data.get('voxels', [])
    for it in vox:
        Voxel(position=Vec3(it['x'], it['y'], it['z']), kind=it.get('kind','grass'))
    world.autogen_enabled = False
    if vox:
        maxy = max(it['y'] for it in vox)
        player.position = Vec3(0, maxy + 3, 0)
    show_toast(f'已從槽 {slot} 載入（{len(vox)} 塊）')

# ---- Input (interactions) ----
def input(key):
    global _use_shader

    # 選擇方塊（1..7）
    if key in tuple(str(i) for i in range(1,8)):
        world.set_kind_by_number(int(key)); refresh_hud()
    if key == 'scroll up':
        world.cycle_kind(+1); refresh_hud()
    if key == 'scroll down':
        world.cycle_kind(-1); refresh_hud()

    # 破壞 / 放置
    if key == 'left mouse down':
        e = mouse.hovered_entity
        if e and getattr(e, 'is_voxel', False):
            destroy(e)
    if key == 'right mouse down':
        e = mouse.hovered_entity
        if e and hasattr(mouse, 'normal'):
            place_pos = e.position + mouse.normal
            if distance(place_pos, player.position) > 1.5:
                Voxel(position=place_pos, kind=world.current_kind)

    # 存檔：F1~F5；讀檔：F6~F10（對應槽 1~5）
    if key == 'f1': save_to_slot(1)
    if key == 'f2': save_to_slot(2)
    if key == 'f3': save_to_slot(3)
    if key == 'f4': save_to_slot(4)
    if key == 'f5': save_to_slot(5)
    if key == 'f6': load_from_slot(1)
    if key == 'f7': load_from_slot(2)
    if key == 'f8': load_from_slot(3)
    if key == 'f9': load_from_slot(4)
    if key == 'f10': load_from_slot(5)

    # 開關自動生成
    if key == 'g':
        world.autogen_enabled = not world.autogen_enabled
        show_toast(f'自動生成：{"開" if world.autogen_enabled else "關"}')

    # shader / 光照
    if key=='h':
        _use_shader = not _use_shader
        for ent in get_all_voxels():
            ent.shader = (basic_lighting_shader if _use_shader else None)
        ground.shader = (basic_lighting_shader if _use_shader else None)
        print('[v13] shader:', 'ON' if _use_shader else 'OFF')

    if key=='j':
        if ambient.color[0] < 150:
            ambient.color=color.rgba(200,200,200,160); sun.color=color.rgb(255,240,220)
        elif ambient.color[0] < 230:
            ambient.color=color.rgba(230,230,230,180); sun.color=color.rgb(255,255,240)
        else:
            ambient.color=color.rgba(140,140,140,140); sun.color=color.rgb(220,210,200)

def update():
    world.update_chunks()

app.run()
