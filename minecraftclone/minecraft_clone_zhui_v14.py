# -*- coding: utf-8 -*-
"""
Ursina Minecraft Clone — ZH-UI Friendly v19 (Chunk Mesh 版)

重點：
- 每個 Chunk 使用「合併 Mesh」來畫方塊，而不是一個 cube 一個 Entity
- 大幅減少 Entity 數量與 draw calls，解決 Windows 顯示「Python 沒回應」卡死問題
- 方塊資料存放在 Chunk 的 3D 陣列中，支援：
    * 左鍵破壞
    * 右鍵放置（依照當前方塊種類）
- 仍保留：
    * 中文 UI
    * 7 種方塊
    * 5 槽存讀
    * 日夜循環（K/O/P/T）
    * 光照 / 亮度（H / J）
    * 音效 / 靜音（M）
"""

from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.mesh import Mesh
from ursina.shaders import basic_lighting_shader
from pathlib import Path
import json, time, math

BASE_DIR = Path(__file__).resolve().parent
application.asset_folder = BASE_DIR
ASSETS_DIR = BASE_DIR / 'assets'
FONT_DIR = ASSETS_DIR / 'font'
SFX_DIR = ASSETS_DIR / 'sfx'
SAVES_DIR = BASE_DIR / 'saves'
SAVES_DIR.mkdir(exist_ok=True)

print('[v19] base_dir =', BASE_DIR)

# ---------- Font ----------
def pick_font_relpath():
    candidates = [
        'assets/font/NotoSansTC-Regular.ttf',
        'assets/font/NotoSansTC-Regular.otf',
        'assets/font/NotoSansTC-VariableFont_wght.ttf',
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
    print('[v19] 使用中文字型：', _font_rel)
else:
    print('[v19] 找不到中文字型 → 英文 UI')

# ---------- Textures + fallback ----------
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

FALLBACK_COLORS = {
    'grass': color.rgb(100, 180, 100),
    'stone': color.rgb(130, 130, 130),
    'brick': color.rgb(180, 70, 60),
    'wood' : color.rgb(140, 100, 60),
    'sand' : color.rgb(220, 210, 160),
    'glass': color.rgba(200, 220, 255, 100),
    'water': color.rgba(80, 120, 255, 140),
}
BLOCK_ORDER = ['grass','stone','brick','wood','sand','glass','water']
BLOCK_INDEX = {name: i for i, name in enumerate(BLOCK_ORDER, start=1)}  # 0 = 空氣

# ---------- SFX ----------
def load_sfx(relpath):
    p = BASE_DIR / relpath
    if p.exists() and p.stat().st_size > 0:
        try:
            return Audio(relpath, loop=False, autoplay=False)
        except Exception as e:
            print('[v19][SFX] 無法載入', relpath, e)
    return None

SFX_PLACE = load_sfx('assets/sfx/place.wav')
SFX_BREAK = load_sfx('assets/sfx/break.wav')
_sfx_muted = False

def play_sfx(a: Audio):
    if a and not _sfx_muted:
        a.stop()
        a.play()

# ---------- World / generation ----------
CHUNK_SIZE = 16
CHUNK_HEIGHT = 32
_use_shader = False

def biome_height(x, z):
    """安全地形高度：6~18，預設 grass，之後要加 noise 再調。"""
    base_height = 8
    # 先用簡單波浪函數，避免依賴 noise 套件
    h = base_height + int(4 * math.sin(x * 0.07) * math.cos(z * 0.07))
    h = max(6, min(18, h))
    return h, 'grass'

# ----- Chunk with merged mesh -----
class Chunk(Entity):
    """
    一個 Chunk 管理一塊 16×32×16 的方塊陣列
    每種方塊一個 mesh Entity，合併所有 cube 的面。
    """
    def __init__(self, world, chunk_pos: Vec3):
        super().__init__(position=chunk_pos)
        self.world = world
        # blocks[x][y][z] = 0 (空氣) 或 BLOCK_INDEX
        self.blocks = [[[0 for _ in range(CHUNK_SIZE)]
                           for _ in range(CHUNK_HEIGHT)]
                           for _ in range(CHUNK_SIZE)]
        # 每一種方塊對應一個 Entity（合併 mesh）
        self.mesh_entities = {}  # kind_name -> Entity
        self.generate_terrain()
        self.rebuild_mesh()

    # --- 基礎地形生成 ---
    def generate_terrain(self):
        for x in range(CHUNK_SIZE):
            wx = int(self.position.x + x)
            for z in range(CHUNK_SIZE):
                wz = int(self.position.z + z)
                h, kind_name = biome_height(wx, wz)
                kind_id = BLOCK_INDEX[kind_name]
                for y in range(min(h, CHUNK_HEIGHT)):
                    self.blocks[x][y][z] = kind_id

    # --- block 讀寫 ---
    def in_bounds(self, x, y, z):
        return (0 <= x < CHUNK_SIZE and
                0 <= y < CHUNK_HEIGHT and
                0 <= z < CHUNK_SIZE)

    def get_block(self, x, y, z):
        if not self.in_bounds(x, y, z):
            return 0
        return self.blocks[x][y][z]

    def set_block(self, x, y, z, kind_id):
        if not self.in_bounds(x, y, z):
            return
        self.blocks[x][y][z] = kind_id

    # --- 世界座標轉成區塊內索引 ---
    def world_to_block(self, world_pos: Vec3):
        lp = world_pos - self.position  # 本地座標
        bx = int(math.floor(lp.x))
        by = int(math.floor(lp.y))
        bz = int(math.floor(lp.z))
        return bx, by, bz

    # --- 將 blocks 陣列重建成 mesh ---
    def rebuild_mesh(self):
        # 先清掉舊的 mesh entity
        for ent in self.mesh_entities.values():
            destroy(ent)
        self.mesh_entities.clear()

        # 為每種方塊收集 mesh 資料
        mesh_data = {name: {'verts': [], 'tris': [], 'uvs': []}
                     for name in BLOCK_ORDER}

        # 每個面的 UV
        quad_uvs = [Vec2(0,0), Vec2(1,0), Vec2(1,1), Vec2(0,1)]

        # 6 個面的偏移與對應頂點
        # 每個面 4 個頂點，接著兩個三角形
        def add_face(md, x, y, z, face):
            """
            face: 'px','nx','py','ny','pz','nz'
            """
            v = md['verts']
            t = md['tris']
            u = md['uvs']
            idx_offset = len(v)

            if face == 'px':   # +X
                v.extend([
                    Vec3(x+1, y,   z),
                    Vec3(x+1, y+1, z),
                    Vec3(x+1, y+1, z+1),
                    Vec3(x+1, y,   z+1),
                ])
            elif face == 'nx': # -X
                v.extend([
                    Vec3(x, y,   z+1),
                    Vec3(x, y+1, z+1),
                    Vec3(x, y+1, z),
                    Vec3(x, y,   z),
                ])
            elif face == 'py': # +Y
                v.extend([
                    Vec3(x,   y+1, z),
                    Vec3(x,   y+1, z+1),
                    Vec3(x+1, y+1, z+1),
                    Vec3(x+1, y+1, z),
                ])
            elif face == 'ny': # -Y
                v.extend([
                    Vec3(x,   y, z+1),
                    Vec3(x,   y, z),
                    Vec3(x+1, y, z),
                    Vec3(x+1, y, z+1),
                ])
            elif face == 'pz': # +Z
                v.extend([
                    Vec3(x+1, y,   z+1),
                    Vec3(x+1, y+1, z+1),
                    Vec3(x,   y+1, z+1),
                    Vec3(x,   y,   z+1),
                ])
            elif face == 'nz': # -Z
                v.extend([
                    Vec3(x,   y,   z),
                    Vec3(x,   y+1, z),
                    Vec3(x+1, y+1, z),
                    Vec3(x+1, y,   z),
                ])

            # 兩個三角形
            t.extend([
                idx_offset, idx_offset+1, idx_offset+2,
                idx_offset, idx_offset+2, idx_offset+3
            ])
            u.extend(quad_uvs)

        # 走訪所有 block，為「暴露在外面」的面建立 geometry
        for x in range(CHUNK_SIZE):
            for y in range(CHUNK_HEIGHT):
                for z in range(CHUNK_SIZE):
                    bid = self.blocks[x][y][z]
                    if bid == 0:
                        continue
                    kind_name = BLOCK_ORDER[bid-1]
                    md = mesh_data[kind_name]

                    # 鄰居是否是空氣
                    if self.get_block(x+1, y, z) == 0:
                        add_face(md, x, y, z, 'px')
                    if self.get_block(x-1, y, z) == 0:
                        add_face(md, x, y, z, 'nx')
                    if self.get_block(x, y+1, z) == 0:
                        add_face(md, x, y, z, 'py')
                    if self.get_block(x, y-1, z) == 0:
                        add_face(md, x, y, z, 'ny')
                    if self.get_block(x, y, z+1) == 0:
                        add_face(md, x, y, z, 'pz')
                    if self.get_block(x, y, z-1) == 0:
                        add_face(md, x, y, z, 'nz')

        # 為每種方塊建立對應 mesh entity
        for kind_name, md in mesh_data.items():
            if not md['verts']:
                continue
            m = Mesh(vertices=md['verts'],
                     triangles=md['tris'],
                     uvs=md['uvs'],
                     static=True)
            tex = BLOCK_TEXTURES.get(kind_name)
            clr = color.white if tex else FALLBACK_COLORS.get(kind_name, color.white)

            ent = Entity(
                parent=self,
                model=m,
                texture=tex,
                color=clr,
                collider='mesh',
                shader=(basic_lighting_shader if _use_shader else None)
            )
            ent.chunk = self          # 讓輸入事件可以找到 chunk
            ent.kind_name = kind_name # 僅供偵錯
            self.mesh_entities[kind_name] = ent

    # --- 依世界座標破壞 / 放置 ---
    def break_block_at_world(self, world_pos: Vec3, normal: Vec3):
        # 稍微往內縮，確保是在方塊裡
        p = world_pos - normal * 0.01
        x, y, z = self.world_to_block(p)
        if not self.in_bounds(x, y, z):
            return False
        if self.blocks[x][y][z] == 0:
            return False
        self.blocks[x][y][z] = 0
        self.rebuild_mesh()
        return True

    def place_block_at_world(self, world_pos: Vec3, normal: Vec3, kind_name: str):
        p = world_pos + normal * 0.01
        x, y, z = self.world_to_block(p)
        if not self.in_bounds(x, y, z):
            return False
        if self.blocks[x][y][z] != 0:
            return False
        kind_id = BLOCK_INDEX.get(kind_name, 0)
        if kind_id == 0:
            return False
        self.blocks[x][y][z] = kind_id
        self.rebuild_mesh()
        return True

    # --- 將本 chunk 所有 block 轉成存檔用的 (世界座標) ---
    def iter_world_blocks(self, cx, cz):
        # cx,cz 是世界 chunk index
        base_x = cx * CHUNK_SIZE
        base_z = cz * CHUNK_SIZE
        for x in range(CHUNK_SIZE):
            for y in range(CHUNK_HEIGHT):
                for z in range(CHUNK_SIZE):
                    bid = self.blocks[x][y][z]
                    if bid == 0:
                        continue
                    kind_name = BLOCK_ORDER[bid-1]
                    yield {
                        'x': base_x + x,
                        'y': y,
                        'z': base_z + z,
                        'kind': kind_name
                    }

# ---------- World 管理 ----------
class World(Entity):
    def __init__(self, player, dev=True):
        super().__init__()
        self.chunks = {}  # (cx,cz) -> Chunk
        self.player = player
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
            self.current_kind_index = n - 1

    def get_or_create_chunk(self, cx, cz):
        k = (cx, cz)
        if k not in self.chunks:
            self.chunks[k] = Chunk(self, Vec3(cx * CHUNK_SIZE, 0, cz * CHUNK_SIZE))
        return self.chunks[k]

    def update_chunks(self):
        if not self.autogen_enabled:
            return
        try:
            cx = int(math.floor(self.player.x)) // CHUNK_SIZE
            cz = int(math.floor(self.player.z)) // CHUNK_SIZE
        except Exception as e:
            print('[v19][update_chunks] player pos 異常：', self.player.position, e)
            return
        for x in range(cx - self.load_radius, cx + self.load_radius + 1):
            for z in range(cz - self.load_radius, cz + self.load_radius + 1):
                self.get_or_create_chunk(x, z)

    def iter_all_blocks(self):
        for (cx, cz), chunk in self.chunks.items():
            yield from chunk.iter_world_blocks(cx, cz)

# ---------- Scene ----------
app = Ursina()

sun = DirectionalLight()
sun.look_at(Vec3(2, -3, -2))
sun.color = color.rgb(255, 240, 220)

sky = Sky()
sky.color = color.rgb(135, 206, 235)

ambient = AmbientLight()
ambient.color = color.rgba(200, 200, 200, 160)

ground = Entity(  # 只是安全用的大地板，實際地形由 chunk 提供
    model='quad',
    rotation_x=-90,
    scale=16,
    y=0,
    color=color.clear,
    collider=None
)

player = FirstPersonController()
player.gravity = 0.5
player.cursor.visible = False
player.position = Vec3(0, 20, 0)

world = World(player, dev=True)
window.fps_counter.enabled = True
world.update_chunks()  # 一開始先生成一圈

# ---------- UI ----------
hud_title = Text(
    text='當前方塊：草地',
    position=(-0.5, 0.45),
    scale=2,
    parent=camera.ui
)
hud_help = Text(
    text='1草 2石 3磚 4木 5沙 6玻璃 7水｜滑鼠左：破壞 右：放置｜F1~F5存 F6~F10讀｜G生成 H光照 J亮度｜K日夜 O慢 P快 T切換 | M靜音',
    position=(-0.5, 0.40),
    scale=1.0,
    parent=camera.ui
)
toast = Text(
    text='',
    origin=(0, 0),
    position=(0, -0.43),
    parent=camera.ui,
    scale=1.1,
    color=color.azure
)
clock_text = Text(
    text='Time: 12:00',
    origin=(0, 0),
    position=(0.35, 0.43),
    parent=camera.ui,
    scale=1.1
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
        'wood' : '木頭',
        'sand' : '沙子',
        'glass': '玻璃',
        'water': '水'
    }
    hud_title.text = f'當前方塊：{names.get(world.current_kind, world.current_kind)}'

refresh_hud()

# ---------- Save / Load ----------
def slot_path(slot: int) -> Path:
    return (BASE_DIR / 'saves' / f'world_slot{slot}.json')

def save_to_slot(slot: int):
    data = {
        'version': 5,
        'time': time.time(),
        'slot': slot,
        'player_pos': [float(player.x), float(player.y), float(player.z)],
        'voxels': list(world.iter_all_blocks())
    }
    path = slot_path(slot)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    show_toast(f'已存到槽 {slot}（{len(data["voxels"])} 塊）')

def clear_world():
    for chunk in list(world.chunks.values()):
        for ent in chunk.mesh_entities.values():
            destroy(ent)
        destroy(chunk)
    world.chunks.clear()

def load_from_slot(slot: int):
    path = slot_path(slot)
    if not path.exists():
        show_toast(f'槽 {slot} 尚無存檔')
        return

    try:
        data = json.loads(path.read_text('utf-8'))
    except Exception as e:
        show_toast(f'讀檔錯誤：{e}')
        return

    clear_world()

    vox = data.get('voxels', [])
    ppos = data.get('player_pos', [0.5, 30, 0.5])

    # 先依方塊平均位置決定中心 chunk，並生成 3x3 chunk
    if vox:
        avg_x = sum(v['x'] for v in vox) / len(vox)
        avg_z = sum(v['z'] for v in vox) / len(vox)
    else:
        avg_x, avg_z = 0.0, 0.0

    center_cx = int(math.floor(avg_x)) // CHUNK_SIZE
    center_cz = int(math.floor(avg_z)) // CHUNK_SIZE

    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            world.get_or_create_chunk(center_cx + dx, center_cz + dz)

    # 把存檔方塊塞回去 chunk blocks
    for v in vox:
        wx, wy, wz = int(v['x']), int(v['y']), int(v['z'])
        kind = v.get('kind', 'grass')
        kind_id = BLOCK_INDEX.get(kind, BLOCK_INDEX['grass'])
        cx = wx // CHUNK_SIZE
        cz = wz // CHUNK_SIZE
        lx = wx - cx * CHUNK_SIZE
        lz = wz - cz * CHUNK_SIZE
        if 0 <= wy < CHUNK_HEIGHT and 0 <= lx < CHUNK_SIZE and 0 <= lz < CHUNK_SIZE:
            chunk = world.get_or_create_chunk(cx, cz)
            chunk.set_block(lx, wy, lz, kind_id)

    # 重建所有 chunk mesh
    for chunk in world.chunks.values():
        chunk.rebuild_mesh()

    # 玩家位置
    try:
        px, py, pz = map(float, ppos)
    except Exception:
        px, py, pz = 0.5, 30, 0.5
    if math.isnan(px) or math.isnan(py) or math.isnan(pz):
        px, py, pz = 0.5, 30, 0.5
    if py < 10:
        py = 10
    player.position = Vec3(px, py, pz)

    world.autogen_enabled = True
    world.update_chunks()

    show_toast(f'已從槽 {slot} 載入（{len(vox)} 塊）')

# ---------- Day / Night ----------
day_enabled = True
day_speed = 0.02
time01 = 0.5  # 0=午夜，0.5=中午

def set_time01(t):
    global time01
    time01 = t % 1.0
    angle = (time01 * 360) - 90
    sun.look_at(Vec3(0, -1, 0))
    sun.rotation_x = angle

    if 0.2 < time01 < 0.8:   # 白天
        k = abs(time01 - 0.5) / 0.3
        sun.color = color.rgb(255, 240 - int(40 * k), 220 - int(60 * k))
        ambient.color = color.rgba(210, 210, 210, 170)
        sky.color = color.rgb(135, 206, 235)
    else:                     # 夜晚
        sun.color = color.rgb(60, 70, 120)
        ambient.color = color.rgba(120, 120, 150, 140)
        sky.color = color.rgb(15, 25, 45)

    hour = int(time01 * 24) % 24
    minute = int((time01 * 24 - hour) * 60)
    clock_text.text = f'Time: {hour:02d}:{minute:02d}'

set_time01(time01)

# ---------- Input ----------
def input(key):
    global _use_shader, day_enabled, day_speed, _sfx_muted

    # 選方塊
    if key in tuple(str(i) for i in range(1, 8)):
        world.set_kind_by_number(int(key))
        refresh_hud()
    if key == 'scroll up':
        world.cycle_kind(+1)
        refresh_hud()
    if key == 'scroll down':
        world.cycle_kind(-1)
        refresh_hud()

    # 互動：破壞 / 放置
    if key == 'left mouse down':
        e = mouse.hovered_entity
        if e and hasattr(e, 'chunk'):
            if e.chunk.break_block_at_world(mouse.world_point, mouse.normal):
                play_sfx(SFX_BREAK)

    if key == 'right mouse down':
        e = mouse.hovered_entity
        if e and hasattr(e, 'chunk'):
            if e.chunk.place_block_at_world(mouse.world_point, mouse.normal,
                                            world.current_kind):
                play_sfx(SFX_PLACE)

    # 存讀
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

    # 自動生成
    if key == 'g':
        world.autogen_enabled = not world.autogen_enabled
        show_toast(f'自動生成：{"開" if world.autogen_enabled else "關"}')

    # shader / 光照
    if key == 'h':
        _use_shader = not _use_shader
        for chunk in world.chunks.values():
            for ent in chunk.mesh_entities.values():
                ent.shader = (basic_lighting_shader if _use_shader else None)
        print('[v19] shader:', 'ON' if _use_shader else 'OFF')

    if key == 'j':
        if ambient.color[0] < 150:
            ambient.color = color.rgba(200, 200, 200, 160)
            sun.color = color.rgb(255, 240, 220)
        elif ambient.color[0] < 230:
            ambient.color = color.rgba(230, 230, 230, 180)
            sun.color = color.rgb(255, 255, 240)
        else:
            ambient.color = color.rgba(140, 140, 140, 140)
            sun.color = color.rgb(220, 210, 200)

    # Day/Night
    if key == 'k':
        day_enabled = not day_enabled
        show_toast(f'日夜循環：{"開" if day_enabled else "關"}')
    if key == 'o':
        day_speed = max(0.001, day_speed * 0.5)
        show_toast(f'日夜速度：{day_speed:.3f}')
    if key == 'p':
        day_speed = min(0.2, day_speed * 2.0)
        show_toast(f'日夜速度：{day_speed:.3f}')
    if key == 't':
        set_time01(0.5 if time01 < 0.5 else 0.0)

    # Mute
    if key == 'm':
        _sfx_muted = not _sfx_muted
        show_toast(f'音效：{"靜音" if _sfx_muted else "開啟"}')

# ---------- Update ----------
def update():
    # 安全防護：玩家位置異常時重設
    if (math.isnan(player.x) or math.isnan(player.y) or math.isnan(player.z) or
        abs(player.x) > 1e6 or abs(player.y) > 1e6 or abs(player.z) > 1e6):
        print('[v19][update] player pos 異常，重設為安全點')
        player.position = Vec3(0, 40, 0)

    world.update_chunks()
    if day_enabled:
        set_time01(time01 + day_speed * time.dt)

app.run()
