# -*- coding: utf-8 -*-
"""
Ursina Minecraft Clone — ZH-UI Friendly v21_final

重點：
- 使用 generate_grass_textures.py 產生的三張貼圖：
    grass_top.png / grass_side.png / grass_bottom.png
  來組成「有上草、側草土、下泥土」的草地方塊。
- 草地方塊改成一個父 Entity + 6 個子面(Entity)：
    上面用 grass_top、下面用 grass_bottom、四面用 grass_side。
  其他方塊仍是單一 cube 貼圖。
- 其餘功能延續前一版：
    * 中文 HUD
    * 7 種方塊選擇
    * F1~F5 存檔、F6~F10 讀檔
    * 日夜循環、光照、音效（若檔案存在）
"""

from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import basic_lighting_shader
from pathlib import Path
import json
import time

# -------------------------------------------------------
# 基本路徑
# -------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
application.asset_folder = BASE_DIR

ASSETS_DIR = BASE_DIR / 'assets'
FONT_DIR   = ASSETS_DIR / 'font'
SFX_DIR    = ASSETS_DIR / 'sfx'
SAVES_DIR  = BASE_DIR / 'saves'
SAVES_DIR.mkdir(exist_ok=True)

print('[v21_final] base_dir =', BASE_DIR)

# -------------------------------------------------------
# 字型：自動找一個可用的中文字型
# -------------------------------------------------------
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
    print('[v21_final] 使用中文字型：', _font_rel)
else:
    print('[v21_final] 找不到中文字型 → 退回英文 UI')

# -------------------------------------------------------
# 工具：安全讀貼圖（避免檔案不存在就爆炸）
# -------------------------------------------------------
def tex_if_exists(relpath: str):
    p = BASE_DIR / relpath
    return relpath if p.exists() and p.stat().st_size > 0 else None

# 包含 grass_top / grass_side / grass_bottom
BLOCK_TEXTURES = {
    # 草地方塊用到的是下面三張，不直接用 'grass' 的單一貼圖
    'grass'        : None,  # 佔位
    'grass_top'    : tex_if_exists('assets/grass_top.png'),
    'grass_side'   : tex_if_exists('assets/grass_side.png'),
    'grass_bottom' : tex_if_exists('assets/grass_bottom.png') or tex_if_exists('assets/dirt.png'),

    # 其他方塊（有的就用，沒有就 fallback 顏色）
    'stone' : tex_if_exists('assets/stone_block.png'),
    'brick' : tex_if_exists('assets/brick_block.png'),
    'wood'  : tex_if_exists('assets/wood.png'),
    'sand'  : tex_if_exists('assets/sand.png'),
    'glass' : tex_if_exists('assets/glass.png'),
    'water' : tex_if_exists('assets/water.png'),
    'dirt'  : tex_if_exists('assets/dirt.png'),
}

FALLBACK_COLORS = {
    'grass'       : color.rgb(100, 180, 100),
    'grass_top'   : color.rgb(100, 180, 100),
    'grass_side'  : color.rgb(120, 90, 40),
    'grass_bottom': color.rgb(110, 80, 40),
    'stone'       : color.rgb(130, 130, 130),
    'brick'       : color.rgb(180, 70, 60),
    'wood'        : color.rgb(140, 100, 60),
    'sand'        : color.rgb(220, 210, 160),
    'glass'       : color.rgba(200, 220, 255, 100),
    'water'       : color.rgba(80, 120, 255, 140),
    'dirt'        : color.rgb(130, 90, 55),
}

# 7 種方塊選單（1~7）
BLOCK_ORDER = ['grass', 'stone', 'brick', 'wood', 'sand', 'glass', 'water']

# -------------------------------------------------------
# 音效（可選）
# -------------------------------------------------------
def load_sfx(relpath):
    p = BASE_DIR / relpath
    if p.exists() and p.stat().st_size > 0:
        try:
            return Audio(relpath, loop=False, autoplay=False)
        except Exception as e:
            print('[v21_final][SFX] 無法載入', relpath, e)
    return None

SFX_PLACE = load_sfx('assets/sfx/place.wav')
SFX_BREAK = load_sfx('assets/sfx/break.wav')
_sfx_muted = False

def play_sfx(a: Audio):
    if a and not _sfx_muted:
        a.stop()
        a.play()

# -------------------------------------------------------
# 世界雜訊地形
# -------------------------------------------------------
CHUNK_SIZE = 16
_use_shader = False   # H 鍵切換用

def biome_height(x, z):
    """簡單雜訊地形；沒有 noise 套件就給固定高度方便測。"""
    try:
        import noise
    except Exception:
        return 8, 'grass'

    try:
        m = noise.pnoise2(x * 0.03, z * 0.03, octaves=3)
        e = noise.pnoise2(x * 0.10, z * 0.10, octaves=4)
    except Exception:
        return 8, 'grass'

    if m < 0.3:
        t = 'stone'
        h = e * 2 + 6
    elif m < 0.6:
        t = 'grass'
        h = e * 3 + 9
    else:
        t = 'brick'
        h = e * 4 + 11
    return int(h), t

# -------------------------------------------------------
# Voxel：v21 草地 = 6 面子 Entity，其它 = 單一 cube
# -------------------------------------------------------

# -------------------------------------------------------
# Voxel（只負責碰撞與邏輯，真正畫面由 Chunk 合併 Mesh 負責）
# -------------------------------------------------------
class Voxel(Entity):
    def __init__(self, chunk, local_pos, position=(0, 0, 0), kind='grass'):
        super().__init__(
            parent=scene,
            position=position,
            model=None,          # 不直接畫立方體，只當成碰撞盒
            origin_y=0.5,
            collider='box',
            scale=1
        )
        self.chunk = chunk
        self.local_pos = local_pos    # (lx, ly, lz) 在 chunk 內的座標
        self.kind = kind
        self.is_voxel = True

    def destroy_self(self):
        destroy(self)


# 建立 Mesh 用的一些常數：6 個面的頂點與鄰居方向
FACE_DEFS = [
    # name,    (dx, dy, dz),  4 個 corner 座標（以方塊中心為 (0,0,0)）
    ('top',    (0, 1, 0),  [Vec3(-.5, .5, -.5), Vec3(.5, .5, -.5), Vec3(.5, .5, .5), Vec3(-.5, .5, .5)]),
    ('bottom', (0,-1, 0),  [Vec3(-.5,-.5,  .5), Vec3(.5,-.5,  .5), Vec3(.5,-.5,-.5), Vec3(-.5,-.5,-.5)]),
    ('front',  (0, 0, 1),  [Vec3(-.5,-.5, .5), Vec3(.5,-.5, .5), Vec3(.5, .5, .5), Vec3(-.5, .5, .5)]),
    ('back',   (0, 0,-1),  [Vec3(.5,-.5,-.5), Vec3(-.5,-.5,-.5), Vec3(-.5, .5,-.5), Vec3(.5, .5,-.5)]),
    ('left',   (-1,0, 0),  [Vec3(-.5,-.5,-.5), Vec3(-.5,-.5, .5), Vec3(-.5, .5, .5), Vec3(-.5, .5,-.5)]),
    ('right',  (1, 0, 0),  [Vec3(.5,-.5, .5), Vec3(.5,-.5,-.5), Vec3(.5, .5,-.5), Vec3(.5, .5, .5)]),
]
UV_QUAD = [Vec2(0,0), Vec2(1,0), Vec2(1,1), Vec2(0,1)]


# -------------------------------------------------------
# Chunk / World
# -------------------------------------------------------
class Chunk(Entity):
    def __init__(self, world, position):
        super().__init__()
        self.world = world
        self.position = position      # chunk 左下角世界座標 (x, 0, z)
        self.voxels = {}              # (lx, ly, lz) -> Voxel
        self.mesh_entities = []       # 合併後的畫面用 Entity
        self.generate()
        self.build_mesh()

    # 原本逐一建立 Voxel，現在多記錄在 self.voxels 裡
    def generate(self):
        for lx in range(CHUNK_SIZE):
            for lz in range(CHUNK_SIZE):
                wx = int(self.position.x + lx)
                wz = int(self.position.z + lz)
                h, t = biome_height(wx, wz)
                for ly in range(h):
                    wy = ly
                    local_pos = (lx, ly, lz)
                    v = Voxel(self, local_pos, position=Vec3(wx, wy, wz), kind=t)
                    self.voxels[local_pos] = v

    # 重新整理本 chunk 的 Mesh（新增／刪除方塊後都要呼叫）
    def build_mesh(self):
        # 先清掉舊的
        for e in self.mesh_entities:
            destroy(e)
        self.mesh_entities.clear()

        if not self.voxels:
            return

        # texture_name -> { 'verts':[], 'tris':[], 'uvs':[] }
        data_by_tex = {}

        for (lx, ly, lz), voxel in self.voxels.items():
            kind = voxel.kind
            wx = self.position.x + lx
            wy = ly
            wz = self.position.z + lz
            center = Vec3(wx, wy, wz)

            for face_name, (dx, dy, dz), corners in FACE_DEFS:
                neighbor_key = (lx + dx, ly + dy, lz + dz)
                if neighbor_key in self.voxels:
                    continue  # 內部面不畫

                # 決定這個面的貼圖 key
                if kind == 'grass':
                    if face_name == 'top':
                        tex_key = 'grass_top'
                    elif face_name == 'bottom':
                        tex_key = 'grass_bottom'
                    else:
                        tex_key = 'grass_side'
                else:
                    tex_key = kind

                tex_name = BLOCK_TEXTURES.get(tex_key)
                if not tex_name:
                    # 沒有對應貼圖時，先用 white_cube，避免程式炸掉
                    tex_name = 'white_cube'

                batch = data_by_tex.setdefault(tex_name, {'verts': [], 'tris': [], 'uvs': []})
                base_index = len(batch['verts'])

                for c in corners:
                    batch['verts'].append(center + c)
                batch['tris'].extend([
                    base_index, base_index + 1, base_index + 2,
                    base_index, base_index + 2, base_index + 3
                ])
                batch['uvs'].extend(UV_QUAD)

        # 產生每一種貼圖的 Mesh Entity
        for tex_name, d in data_by_tex.items():
            if not d['verts']:
                continue
            mesh = Mesh(
                vertices=d['verts'],
                triangles=d['tris'],
                uvs=d['uvs'],
                mode='triangle'
            )
            mesh.generate()
            ent = Entity(
                parent=scene,
                model=mesh,
                texture=tex_name,
                collider=None
            )
            self.mesh_entities.append(ent)

    def clear(self):
        # 清掉所有邏輯方塊與 mesh
        for v in list(self.voxels.values()):
            destroy(v)
        self.voxels.clear()
        for e in self.mesh_entities:
            destroy(e)
        self.mesh_entities.clear()

    def remove_voxel(self, voxel):
        key = voxel.local_pos
        if key in self.voxels:
            del self.voxels[key]
        voxel.destroy_self()
        self.build_mesh()


class World(Entity):
    def __init__(self, player, dev=True):
        super().__init__()
        self.chunks = {}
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

    # 取得或建立指定 chunk
    def ensure_chunk(self, cx, cz):
        key = (cx, cz)
        if key not in self.chunks:
            self.chunks[key] = Chunk(self, Vec3(cx * CHUNK_SIZE, 0, cz * CHUNK_SIZE))
        return self.chunks[key]

    # 給世界座標新增／覆蓋一個方塊
    def set_block_at(self, pos: Vec3, kind: str):
        x = int(round(pos.x))
        y = int(round(pos.y))
        z = int(round(pos.z))

        cx = x // CHUNK_SIZE
        cz = z // CHUNK_SIZE
        lx = x - cx * CHUNK_SIZE
        lz = z - cz * CHUNK_SIZE

        chunk = self.ensure_chunk(cx, cz)
        local_pos = (lx, y, lz)

        old = chunk.voxels.get(local_pos)
        if old:
            old.destroy_self()

        v = Voxel(chunk, local_pos, position=Vec3(x, y, z), kind=kind)
        chunk.voxels[local_pos] = v
        chunk.build_mesh()
        return v

    def update_chunks(self):
        if not self.autogen_enabled:
            return
        cx = int(self.player.x) // CHUNK_SIZE
        cz = int(self.player.z) // CHUNK_SIZE
        for x in range(cx - self.load_radius, cx + self.load_radius + 1):
            for z in range(cz - self.load_radius, cz + self.load_radius + 1):
                self.ensure_chunk(x, z)
# -------------------------------------------------------
# 場景 + 光照 + 地板 + 玩家 + 世界
# -------------------------------------------------------
app = Ursina()

sun = DirectionalLight()
sun.look_at(Vec3(2, -3, -2))
sun.color = color.rgb(255, 240, 220)

sky = Sky()
sky.color = color.rgb(135, 206, 235)

ambient = AmbientLight()
ambient.color = color.rgba(200, 200, 200, 160)

# 地板用草地 top 貼圖，沒有就退回舊 grass_block / white_cube
ground_tex = (
    BLOCK_TEXTURES.get('grass_top') or
    tex_if_exists('assets/grass_block.png') or
    'white_cube'
)
ground_col = color.white if ground_tex else FALLBACK_COLORS['grass']

ground = Entity(
    model='cube',
    scale=(256, 1, 256),
    y=-0.5,
    texture=ground_tex,
    color=ground_col,
    collider='box'
)

# 玩家
player = FirstPersonController()
player.gravity = 0.5
player.cursor.visible = False
player.position = Vec3(0, 20, 0)   # 一開始在空中，避免卡在地板裡

# 世界
world = World(player, dev=True)
window.fps_counter.enabled = True

# 先生成一次附近地形，避免剛進遊戲只有地板
world.update_chunks()

# -------------------------------------------------------
# UI（中文說明）
# -------------------------------------------------------
hud_title = Text(
    text='當前方塊：草地',
    position=(-0.5, 0.45),
    scale=2,
    parent=camera.ui
)
hud_help = Text(
    text='1草 2石 3磚 4木 5沙 6玻璃 7水｜滑鼠左：破壞 右：放置｜F1~F5存 F6~F10讀｜G生成 H光照 J亮度｜K日夜 O慢 P快 T切換｜M靜音',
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

# -------------------------------------------------------
# 存／讀檔
# -------------------------------------------------------
def slot_path(slot: int) -> Path:
    return (BASE_DIR / 'saves' / f'world_slot{slot}.json')

def get_all_voxels():
    return [e for e in scene.entities if getattr(e, 'is_voxel', False)]

def save_to_slot(slot: int):
    voxels = get_all_voxels()
    data = {
        'version': 4,
        'time': time.time(),
        'slot': slot,
        'voxels': [
            {
                'x': float(v.x),
                'y': float(v.y),
                'z': float(v.z),
                'kind': v.kind
            }
            for v in voxels
        ]
    }
    path = slot_path(slot)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    show_toast(f'已存到槽 {slot}（{len(voxels)} 塊）')


def clear_voxels():
    # 透過 World / Chunk 把所有方塊與 mesh 一次清除
    for ch in list(world.chunks.values()):
        ch.clear()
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

    clear_voxels()

    vox = data.get('voxels', [])

    for it in vox:
        Voxel(
            position=Vec3(it['x'], it['y'], it['z']),
            kind=it.get('kind', 'grass')
        )

    if vox:
        highest = max(vox, key=lambda v: v['y'])
        px, py, pz = highest['x'], highest['y'], highest['z']
        player.position = Vec3(px, py + 5, pz)
    else:
        player.position = Vec3(0, 20, 0)

    world.autogen_enabled = True
    world.update_chunks()

    show_toast(f'已從槽 {slot} 載入（{len(vox)} 塊）')

# -------------------------------------------------------
# 日夜循環
# -------------------------------------------------------
day_enabled = True
day_speed   = 0.02
time01      = 0.5   # 0..1

def set_time01(t):
    global time01
    time01 = t % 1.0

    angle = (time01 * 360) - 90
    sun.look_at(Vec3(0, -1, 0))
    sun.rotation_x = angle

    if 0.2 < time01 < 0.8:
        k = abs(time01 - 0.5) / 0.3
        sun.color = color.rgb(255, 240 - int(40 * k), 220 - int(60 * k))
        ambient.color = color.rgba(210, 210, 210, 170)
        sky.color = color.rgb(135, 206, 235)
    else:
        sun.color = color.rgb(60, 70, 120)
        ambient.color = color.rgba(120, 120, 150, 140)
        sky.color = color.rgb(15, 25, 45)

    hour = int(time01 * 24) % 24
    minute = int((time01 * 24 - hour) * 60)
    clock_text.text = f'Time: {hour:02d}:{minute:02d}'

set_time01(time01)

# -------------------------------------------------------
# Input
# -------------------------------------------------------
def input(key):
    global _use_shader, day_enabled, day_speed, _sfx_muted

    # 方塊選擇
    if key in tuple(str(i) for i in range(1, 8)):
        world.set_kind_by_number(int(key))
        refresh_hud()
    if key == 'scroll up':
        world.cycle_kind(+1)
        refresh_hud()
    if key == 'scroll down':
        world.cycle_kind(-1)
        refresh_hud()

    # 左鍵破壞
    if key == 'left mouse down':
        e = mouse.hovered_entity
        if e and isinstance(e, Voxel):
            # 讓 chunk 自己處理刪除與重建 mesh
            if getattr(e, 'chunk', None) is not None:
                e.chunk.remove_voxel(e)
            else:
                e.destroy_self()
            play_sfx(SFX_BREAK)
    # 右鍵放置
    if key == 'right mouse down':
        e = mouse.hovered_entity
        if e and hasattr(mouse, 'normal'):
            place_pos = e.position + mouse.normal
            if distance(place_pos, player.position) > 1.5:
                world.set_block_at(place_pos, world.current_kind)
                play_sfx(SFX_PLACE)

    # 存檔
    if key == 'f1': save_to_slot(1)
    if key == 'f2': save_to_slot(2)
    if key == 'f3': save_to_slot(3)
    if key == 'f4': save_to_slot(4)
    if key == 'f5': save_to_slot(5)
    # 讀檔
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
        shader = basic_lighting_shader if _use_shader else None
        # 套用在所有 chunk mesh 上
        for ch in world.chunks.values():
            for ent in ch.mesh_entities:
                ent.shader = shader
        ground.shader = shader
        print('[v22_chunkmesh] shader:', 'ON' if _use_shader else 'OFF')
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

    # 日夜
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

    # 靜音
    if key == 'm':
        _sfx_muted = not _sfx_muted
        show_toast(f'音效：{"靜音" if _sfx_muted else "開啟"}')

# -------------------------------------------------------
# Update
# -------------------------------------------------------
def update():
    world.update_chunks()
    if day_enabled:
        set_time01(time01 + day_speed * time.dt)

app.run()