# -*- coding: utf-8 -*-
"""
Minecraft Clone v20 - Final
- Grass 方塊使用 Minecraft 風格：
  - 上方是空氣：頂面 grass_top (flip_y)，側面 grass_block，底面 dirt
  - 上方被覆蓋：頂面 dirt，側面 grass_block，底面 dirt
- 支援 Chunk Mesh（合併 mesh）
- Save / Load (F1~F5 存 / F6~F10 讀)
- 日夜循環 / 時間速度調整
- PyInstaller EXE 友善路徑
- 螢幕中央準心 +
"""

from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.mesh import Mesh
from pathlib import Path
import json, math, time, sys

# ------------------------------------------------------------
# Base dir (支援 PyInstaller)
# ------------------------------------------------------------
def get_base_dir() -> Path:
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent

BASE_DIR = get_base_dir()
application.asset_folder = BASE_DIR

ASSETS_DIR = BASE_DIR / 'assets'
FONT_DIR   = ASSETS_DIR / 'font'
SAVES_DIR  = BASE_DIR / 'saves'
SAVES_DIR.mkdir(exist_ok=True)

print('[v20] base_dir =', BASE_DIR)

# ------------------------------------------------------------
# Font
# ------------------------------------------------------------
def pick_font_relpath():
    candidates = [
        'assets/font/NotoSansTC-Regular.ttf',
        'assets/font/NotoSansTC-Regular.otf',
        'assets/font/NotoSansHK-Regular.otf',
        'assets/font/NotoSansHK-Regular.ttf',
    ]
    for rel in candidates:
        p = BASE_DIR / rel
        if p.exists() and p.stat().st_size > 0:
            return rel
    return None

_font_rel = pick_font_relpath()
if _font_rel:
    Text.default_font = _font_rel
    print('[v20] 使用中文字型：', _font_rel)
else:
    print('[v20] 未找到中文字型，使用預設字型')

# ------------------------------------------------------------
# Helper
# ------------------------------------------------------------
def tex_if_exists(relpath: str):
    p = BASE_DIR / relpath
    return relpath if p.exists() and p.stat().st_size > 0 else None

def load_sfx(relpath: str):
    p = BASE_DIR / relpath
    if p.exists() and p.stat().st_size > 0:
        try:
            return Audio(relpath, loop=False, autoplay=False)
        except Exception as e:
            print('load_sfx error:', e)
    return None

# ------------------------------------------------------------
# Block / Texture 定義
# ------------------------------------------------------------

BLOCK_ORDER = ['grass', 'stone', 'brick', 'wood', 'sand', 'glass', 'water']
BLOCK_INDEX = {name: i for i, name in enumerate(BLOCK_ORDER, start=1)}  # 0=空氣

# 先處理 grass_top：載入後 flip_y
_grass_top_rel = tex_if_exists('assets/grass_top.png') or tex_if_exists('assets/grass_topview.png')
if _grass_top_rel:
    try:
        _grass_top_tex = load_texture(_grass_top_rel)
        _grass_top_tex.set_flipy(True)   # ★ 這裡把圖上下翻轉
        print('[v20] grass_top 使用貼圖並 flip_y：', _grass_top_rel)
    except Exception as e:
        print('[v20] 載入 grass_top 失敗：', e)
        _grass_top_tex = None
else:
    _grass_top_tex = None
    print('[v20] 找不到 grass_top/grass_topview 貼圖，改用顏色填充')

BLOCK_TEXTURES = {
    # Grass 系列
    'grass_top':  _grass_top_tex,
    # ★ 側面使用 grass_block.png（你上傳的那張「上草下土」）
    'grass_side': tex_if_exists('assets/grass_block.png'),
    'dirt':       tex_if_exists('assets/dirt.png'),

    # 其他方塊
    'stone': tex_if_exists('assets/stone_block.png'),
    'brick': tex_if_exists('assets/brick_block.png'),
    'wood':  tex_if_exists('assets/wood.png'),
    'sand':  tex_if_exists('assets/sand.png'),
    'glass': tex_if_exists('assets/glass.png'),
    'water': tex_if_exists('assets/water.png'),
}

FALLBACK_COLORS = {
    'grass_top':  color.rgb(120,180,120),
    'grass_side': color.rgb(110,160,90),
    'dirt':       color.rgb(140,100,70),

    'stone': color.rgb(130,130,130),
    'brick': color.rgb(180,60,60),
    'wood':  color.rgb(150,120,80),
    'sand':  color.rgb(240,225,170),
    'glass': color.rgba(200,220,255,100),
    'water': color.rgba(70,110,255,140),
}

# 音效（如果沒有 wav 也 OK）
SFX_PLACE = load_sfx('assets/place.wav')
SFX_BREAK = load_sfx('assets/break.wav')
_sfx_muted = False

def play_sfx(a: Audio):
    if a and not _sfx_muted:
        a.stop()
        a.play()

# ------------------------------------------------------------
# 地形參數 / 噪音
# ------------------------------------------------------------
CHUNK_SIZE   = 16
CHUNK_HEIGHT = 32

def biome_height(x, z):
    base_height = 12
    h = base_height + int(4 * math.sin(x * 0.07) * math.cos(z * 0.07))
    h = max(6, min(22, h))
    return h, 'grass'

# ------------------------------------------------------------
# Chunk 類別（合併 mesh）
# ------------------------------------------------------------
class Chunk(Entity):
    def __init__(self, world, chunk_pos: Vec3):
        super().__init__(position=chunk_pos)
        self.world = world

        # blocks[x][y][z] = BLOCK_INDEX or 0
        self.blocks = [
            [[0 for _ in range(CHUNK_SIZE)]
                for _ in range(CHUNK_HEIGHT)]
                for _ in range(CHUNK_SIZE)
        ]

        self.mesh_entities = {}
        self.generate_terrain()
        self.rebuild_mesh()

    # 生成初始地形
    def generate_terrain(self):
        for x in range(CHUNK_SIZE):
            wx = int(self.position.x + x)
            for z in range(CHUNK_SIZE):
                wz = int(self.position.z + z)
                h, kind = biome_height(wx, wz)
                kind_id = BLOCK_INDEX[kind]
                for y in range(min(h, CHUNK_HEIGHT)):
                    self.blocks[x][y][z] = kind_id

    def in_bounds(self, x, y, z):
        return (0 <= x < CHUNK_SIZE and
                0 <= y < CHUNK_HEIGHT and
                0 <= z < CHUNK_SIZE)

    def get_block(self, x, y, z):
        if not self.in_bounds(x, y, z):
            return 0
        return self.blocks[x][y][z]

    def set_block(self, x, y, z, kind_id):
        if self.in_bounds(x, y, z):
            self.blocks[x][y][z] = kind_id

    def world_to_block(self, world_pos: Vec3):
        lp = world_pos - self.position
        return int(lp.x), int(lp.y), int(lp.z)

    # 重新產生 Mesh（合併）
    def rebuild_mesh(self):
        # 清除舊 Mesh
        for e in self.mesh_entities.values():
            destroy(e)
        self.mesh_entities.clear()

        mesh_data = {
            'grass_top':  {'verts': [], 'tris': [], 'uvs': []},
            'grass_side': {'verts': [], 'tris': [], 'uvs': []},
            'dirt':       {'verts': [], 'tris': [], 'uvs': []},

            'stone': {'verts': [], 'tris': [], 'uvs': []},
            'brick': {'verts': [], 'tris': [], 'uvs': []},
            'wood':  {'verts': [], 'tris': [], 'uvs': []},
            'sand':  {'verts': [], 'tris': [], 'uvs': []},
            'glass': {'verts': [], 'tris': [], 'uvs': []},
            'water': {'verts': [], 'tris': [], 'uvs': []},
        }

        quad_uvs = [Vec2(0,0), Vec2(1,0), Vec2(1,1), Vec2(0,1)]

        def add_face(md, x, y, z, face):
            v = md['verts']
            t = md['tris']
            u = md['uvs']
            idx = len(v)

            if face == 'px':
                v.extend([
                    Vec3(x+1,y,z), Vec3(x+1,y+1,z),
                    Vec3(x+1,y+1,z+1), Vec3(x+1,y,z+1),
                ])
            elif face == 'nx':
                v.extend([
                    Vec3(x,y,z+1), Vec3(x,y+1,z+1),
                    Vec3(x,y+1,z), Vec3(x,y,z),
                ])
            elif face == 'py':
                v.extend([
                    Vec3(x,y+1,z), Vec3(x,y+1,z+1),
                    Vec3(x+1,y+1,z+1), Vec3(x+1,y+1,z),
                ])
            elif face == 'ny':
                v.extend([
                    Vec3(x,y,z+1), Vec3(x,y,z),
                    Vec3(x+1,y,z), Vec3(x+1,y,z+1),
                ])
            elif face == 'pz':
                v.extend([
                    Vec3(x+1,y,z+1), Vec3(x+1,y+1,z+1),
                    Vec3(x,y+1,z+1), Vec3(x,y,z+1),
                ])
            elif face == 'nz':
                v.extend([
                    Vec3(x,y,z), Vec3(x,y+1,z),
                    Vec3(x+1,y+1,z), Vec3(x+1,y,z),
                ])

            t.extend([idx, idx+1, idx+2, idx, idx+2, idx+3])
            u.extend(quad_uvs)

        # 掃所有方塊
        for x in range(CHUNK_SIZE):
            for y in range(CHUNK_HEIGHT):
                for z in range(CHUNK_SIZE):
                    bid = self.blocks[x][y][z]
                    if bid == 0:
                        continue

                    kind_name = BLOCK_ORDER[bid-1]

                    # ------------ Grass：Minecraft 邏輯 ------------
                    if kind_name == 'grass':
                        # 側面 → grass_side
                        if self.get_block(x+1,y,z) == 0:
                            add_face(mesh_data['grass_side'], x,y,z,'px')
                        if self.get_block(x-1,y,z) == 0:
                            add_face(mesh_data['grass_side'], x,y,z,'nx')
                        if self.get_block(x,y,z+1) == 0:
                            add_face(mesh_data['grass_side'], x,y,z,'pz')
                        if self.get_block(x,y,z-1) == 0:
                            add_face(mesh_data['grass_side'], x,y,z,'nz')

                        # 頂面：上方空氣 → grass_top，否則 dirt
                        above = self.get_block(x, y+1, z)
                        if above == 0:
                            add_face(mesh_data['grass_top'], x,y,z,'py')
                        else:
                            add_face(mesh_data['dirt'], x,y,z,'py')

                        # 底面：暴露時為 dirt
                        if self.get_block(x, y-1, z) == 0:
                            add_face(mesh_data['dirt'], x,y,z,'ny')
                        continue

                    # 其他方塊：六面同貼圖
                    tex_key = kind_name
                    md = mesh_data.get(tex_key)
                    if md is None:
                        continue

                    if self.get_block(x+1,y,z) == 0:
                        add_face(md, x,y,z,'px')
                    if self.get_block(x-1,y,z) == 0:
                        add_face(md, x,y,z,'nx')
                    if self.get_block(x,y+1,z) == 0:
                        add_face(md, x,y,z,'py')
                    if self.get_block(x,y-1,z) == 0:
                        add_face(md, x,y,z,'ny')
                    if self.get_block(x,y,z+1) == 0:
                        add_face(md, x,y,z,'pz')
                    if self.get_block(x,y,z-1) == 0:
                        add_face(md, x,y,z,'nz')

        # 建立 mesh entity
        for tex_key, md in mesh_data.items():
            if not md['verts']:
                continue
            m = Mesh(
                vertices=md['verts'],
                triangles=md['tris'],
                uvs=md['uvs'],
                static=True
            )
            tex = BLOCK_TEXTURES.get(tex_key)
            col = color.white if tex else FALLBACK_COLORS.get(tex_key, color.white)

            ent = Entity(
                parent=self,
                model=m,
                texture=tex,
                color=col,
                collider='mesh'
            )
            ent.chunk = self
            self.mesh_entities[tex_key] = ent

# ------------------------------------------------------------
# World
# ------------------------------------------------------------
class World(Entity):
    def __init__(self, player, dev=True):
        super().__init__()
        self.player = player
        self.chunks = {}    # (cx,cz) -> Chunk
        self.load_radius = 1 if dev else 0
        self.current_kind_index = 0
        self.autogen_enabled = True

    @property
    def current_kind(self):
        return BLOCK_ORDER[self.current_kind_index]

    def cycle_kind(self, step):
        self.current_kind_index = (self.current_kind_index + step) % len(BLOCK_ORDER)

    def set_kind_by_number(self, n: int):
        if 1 <= n <= len(BLOCK_ORDER):
            self.current_kind_index = n - 1

    def get_or_create_chunk(self, cx, cz) -> Chunk:
        key = (cx, cz)
        if key not in self.chunks:
            self.chunks[key] = Chunk(self, Vec3(cx*CHUNK_SIZE, 0, cz*CHUNK_SIZE))
        return self.chunks[key]

    def update_chunks(self):
        if not self.autogen_enabled:
            return
        try:
            px, pz = float(self.player.x), float(self.player.z)
        except:
            return
        cx = int(math.floor(px)) // CHUNK_SIZE
        cz = int(math.floor(pz)) // CHUNK_SIZE
        for x in range(cx - self.load_radius, cx + self.load_radius + 1):
            for z in range(cz - self.load_radius, cz + self.load_radius + 1):
                self.get_or_create_chunk(x, z)

    # 供存檔使用
    def iter_all_blocks(self):
        for (cx, cz), ch in self.chunks.items():
            base_x = cx * CHUNK_SIZE
            base_z = cz * CHUNK_SIZE
            for x in range(CHUNK_SIZE):
                for y in range(CHUNK_HEIGHT):
                    for z in range(CHUNK_SIZE):
                        bid = ch.blocks[x][y][z]
                        if bid == 0:
                            continue
                        kind = BLOCK_ORDER[bid-1]
                        yield {
                            'x': base_x + x,
                            'y': y,
                            'z': base_z + z,
                            'kind': kind,
                        }

# ------------------------------------------------------------
# 建立 App / 世界 / 玩家 / UI
# ------------------------------------------------------------
app = Ursina()

# 光線、天空
sun = DirectionalLight()
sun.look_at(Vec3(2, -3, -2))
sun.color = color.rgb(255, 240, 220)

ambient = AmbientLight()
ambient.color = color.rgba(200, 200, 200, 170)

sky = Sky()
sky.color = color.rgb(135, 206, 235)

# 玩家
player = FirstPersonController()
player.gravity = 0.5
player.cursor.visible = False   # 我們自己畫準心
player.position = Vec3(0, 20, 0)

# 世界
world = World(player, dev=True)
world.update_chunks()

window.fps_counter.enabled = True

# UI 文字
hud_title = Text(
    text='當前方塊：草地',
    position=(-0.5, 0.45),
    scale=2,
    parent=camera.ui
)
hud_help = Text(
    text='1草 2石 3磚 4木 5沙 6玻璃 7水｜滑鼠左：破壞 右：放置｜F1~F5存 F6~F10讀｜G生成 H光照 J亮度｜K日夜 O慢 P快｜M靜音',
    position=(-0.5, 0.40),
    scale=0.9,
    parent=camera.ui
)
toast = Text(
    text='',
    origin=(0,0),
    position=(0,-0.43),
    parent=camera.ui,
    scale=1.1,
    color=color.azure
)
clock_text = Text(
    text='Time: 12:00',
    origin=(0,0),
    position=(0.35,0.43),
    parent=camera.ui,
    scale=1.1
)

# 準心（畫面中央的 +）
crosshair = Text(
    text='+',
    origin=(0, 0),
    position=(0, 0),
    parent=camera.ui,
    scale=2,
    color=color.white
)

def show_toast(msg, seconds=1.5):
    toast.text = msg
    def _clear():
        toast.text = ''
    invoke(_clear, delay=seconds)

def refresh_hud():
    names = {
        'grass': '草地',
        'stone': '石頭',
        'brick': '磚塊',
        'wood':  '木頭',
        'sand':  '沙子',
        'glass': '玻璃',
        'water': '水',
    }
    hud_title.text = f'當前方塊：{names.get(world.current_kind, world.current_kind)}'

refresh_hud()

# ------------------------------------------------------------
# Save / Load
# ------------------------------------------------------------
def slot_path(slot: int) -> Path:
    return SAVES_DIR / f'world_slot{slot}.json'

def save_to_slot(slot: int):
    data = list(world.iter_all_blocks())
    try:
        with open(slot_path(slot), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        show_toast(f'已儲存到 Slot {slot}')
    except Exception as e:
        print('save error:', e)
        show_toast('存檔失敗')

def load_from_slot(slot: int):
    p = slot_path(slot)
    if not p.exists():
        show_toast(f'Slot {slot} 無資料')
        return
    try:
        with open(p, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print('load error:', e)
        show_toast('載入失敗')
        return

    clear_world()

    for blk in data:
        x, y, z = blk['x'], blk['y'], blk['z']
        kind = blk['kind']
        kind_id = BLOCK_INDEX.get(kind, 0)

        cx = x // CHUNK_SIZE
        cz = z // CHUNK_SIZE
        lx = x - cx * CHUNK_SIZE
        lz = z - cz * CHUNK_SIZE

        ch = world.get_or_create_chunk(cx, cz)
        if ch.in_bounds(lx, y, lz):
            ch.blocks[lx][y][lz] = kind_id

    for ch in world.chunks.values():
        ch.rebuild_mesh()

    show_toast(f'Slot {slot} 已載入')

# ------------------------------------------------------------
# 日夜循環
# ------------------------------------------------------------
game_time  = 12.0   # 小時
time_speed = 0.03   # 時間倍率

def update_day_night(dt):
    global game_time
    game_time += dt * time_speed
    if game_time >= 24:
        game_time -= 24

    hh = int(game_time)
    mm = int((game_time - hh) * 60)
    clock_text.text = f'Time: {hh:02}:{mm:02}'

    if 6 <= game_time <= 18:
        sun.color = color.rgb(255,240,220)
        sky.color = color.rgb(135,206,235)
    else:
        sun.color = color.rgb(60,80,100)
        sky.color = color.rgb(20,30,40)

# ------------------------------------------------------------
# 放置 / 移除方塊
# ------------------------------------------------------------
def place_block(ent):
    world_pos = mouse.world_point + mouse.normal
    if world_pos is None:
        return
    wx, wy, wz = int(world_pos.x), int(world_pos.y), int(world_pos.z)

    cx = wx // CHUNK_SIZE
    cz = wz // CHUNK_SIZE
    lx = wx - cx * CHUNK_SIZE
    lz = wz - cz * CHUNK_SIZE

    ch = world.get_or_create_chunk(cx, cz)
    if ch.in_bounds(lx, wy, lz):
        ch.blocks[lx][wy][lz] = BLOCK_INDEX[world.current_kind]
        ch.rebuild_mesh()

def remove_block(ent, destroy_mode=False):
    world_pos = mouse.world_point
    if world_pos is None:
        return
    wx, wy, wz = int(world_pos.x), int(world_pos.y), int(world_pos.z)

    cx = wx // CHUNK_SIZE
    cz = wz // CHUNK_SIZE
    lx = wx - cx * CHUNK_SIZE
    lz = wz - cz * CHUNK_SIZE

    ch = world.get_or_create_chunk(cx, cz)
    if ch.in_bounds(lx, wy, lz):
        ch.blocks[lx][wy][lz] = 0
        ch.rebuild_mesh()

def clear_world():
    for ch in world.chunks.values():
        for ent in ch.mesh_entities.values():
            destroy(ent)
        destroy(ch)
    world.chunks.clear()

# ------------------------------------------------------------
# 玩家輸入
# ------------------------------------------------------------
def input(key):
    global time_speed, game_time, _sfx_muted

    # 左鍵破壞
    if key == 'left mouse down':
        if mouse.hovered_entity and hasattr(mouse.hovered_entity, 'chunk'):
            play_sfx(SFX_BREAK)
            remove_block(mouse.hovered_entity)

    # 右鍵放置
    elif key == 'right mouse down':
        if mouse.hovered_entity and hasattr(mouse.hovered_entity, 'chunk'):
            play_sfx(SFX_PLACE)
            place_block(mouse.hovered_entity)

    # 數字鍵選方塊
    if key in ('1','2','3','4','5','6','7'):
        world.set_kind_by_number(int(key))
        refresh_hud()

    # F1~F5 存 / F6~F10 讀
    if key.startswith('f'):
        try:
            n = int(key[1:])
        except:
            n = None
        if n is not None:
            if 1 <= n <= 5:
                save_to_slot(n)
            elif 6 <= n <= 10:
                load_from_slot(n-5)

    # G：重生世界
    if key == 'g':
        clear_world()
        world.update_chunks()
        show_toast('世界已重新生成')

    # H / J：光照
    if key == 'h':
        sun.color = color.rgb(255,240,220)
        show_toast('光照已重置')
    if key == 'j':
        sun.color = color.rgb(150,150,150)
        show_toast('光照偏暗')

    # K：日夜切換
    if key == 'k':
        game_time = 22 if game_time < 12 else 12
        show_toast('切換日夜')

    # O / P：時間速度
    if key == 'o':
        time_speed = max(0.005, time_speed * 0.5)
        show_toast(f'時間速度：{time_speed:.3f}')
    if key == 'p':
        time_speed = min(0.5, time_speed * 2)
        show_toast(f'時間速度：{time_speed:.3f}')

    # M：音效開關
    if key == 'm':
        _sfx_muted = not _sfx_muted
        show_toast('音效：關' if _sfx_muted else '音效：開')

# ------------------------------------------------------------
# update
# ------------------------------------------------------------
def update():
    world.update_chunks()
    update_day_night(time.dt)

# ------------------------------------------------------------
# run
# ------------------------------------------------------------
app.run()
