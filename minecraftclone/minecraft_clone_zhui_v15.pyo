
# -*- coding: utf-8 -*-
"""
Ursina Minecraft Clone — ZH-UI Friendly v15
新增：🧱方塊掉落重力效果
- 預設只有「沙子 sand」會掉落（像 Minecraft 的沙/砂礫）
- 可按 **V** 切換「所有方塊也掉落」模式（再次按關閉）
- **B**：重新掃描附近懸空方塊並觸發掉落
- 掉落會偵測地面(y=0)與其他方塊，落地後轉回靜態方塊
- 存檔仍只會儲存靜態方塊（掉落中的不會存）

沿用 v14：中文 UI、自動字型、7 種方塊、5 槽存讀、日夜循環、音效等
"""
from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
from ursina.shaders import basic_lighting_shader
from pathlib import Path
import json, time

BASE_DIR = Path(__file__).resolve().parent
application.asset_folder = BASE_DIR
ASSETS_DIR = BASE_DIR / 'assets'
SAVES_DIR = BASE_DIR / 'saves'
SAVES_DIR.mkdir(exist_ok=True)

print('[v15] base_dir =', BASE_DIR)

# ---------- Font (relative path, auto-detect) ----------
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
    print('[v15] 使用中文字型：', _font_rel)
else:
    print('[v15] 找不到中文字型 → 英文 UI')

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

# ---------- Optional SFX (reuse from v14) ----------
def load_sfx(relpath):
    p = BASE_DIR / relpath
    if p.exists() and p.stat().st_size > 0:
        try:
            return Audio(relpath, loop=False, autoplay=False)
        except Exception as e:
            print('[v15][SFX] 無法載入', relpath, e)
    return None

SFX_PLACE = load_sfx('assets/sfx/place.wav')
SFX_BREAK = load_sfx('assets/sfx/break.wav')
_sfx_muted = False
def play_sfx(a: Audio):
    if a and not _sfx_muted:
        a.stop(); a.play()

# ---------- World / generation ----------
CHUNK_SIZE = 16
_use_shader = False

def biome_height(x, z):
    try:
        import noise
    except Exception:
        return 8, 'grass'
    m = noise.pnoise2(x*0.03, z*0.03, octaves=3)
    e = noise.pnoise2(x*0.1, z*0.1, octaves=4)
    if m<0.3: t='stone'; h=e*2+5
    elif m<0.6: t='grass'; h=e*3+8
    else: t='brick'; h=e*4+10
    return int(h), t

# --- voxel registry for fast lookup ---
def key_from_vec3(v: Vec3): return (int(round(v.x)), int(round(v.y)), int(round(v.z)))

class Voxel(Entity):
    def __init__(self, position=(0,0,0), kind='grass'):
        tex = BLOCK_TEXTURES.get(kind)
        clr = color.white if tex else FALLBACK_COLORS.get(kind, color.white)
        super().__init__(
            parent=scene, position=position, model='cube', origin_y=0.5,
            texture=tex, shader=(basic_lighting_shader if _use_shader else None),
            color=clr, collider='box', scale=1
        )
        if kind in ('glass','water'):
            self.alpha = clr[3] / 255 if tex is None else 0.6
            self.double_sided = True
        self.kind = kind
        self.is_voxel = True
        world.register_voxel(self)

class FallingVoxel(Entity):
    """Temporary falling entity; when landing it converts back into a Voxel."""
    def __init__(self, position=(0,0,0), kind='sand'):
        tex = BLOCK_TEXTURES.get(kind)
        clr = color.white if tex else FALLBACK_COLORS.get(kind, color.white)
        super().__init__(
            parent=scene, position=Vec3(*position), model='cube', origin_y=0.5,
            texture=tex, shader=(basic_lighting_shader if _use_shader else None),
            color=clr, collider=None, scale=1
        )
        self.kind = kind
        self.vy = 0.0
        self.gravity = 24.0  # falling acceleration
        self.is_falling = True
    def step(self):
        # integrate
        self.vy -= self.gravity * time.dt
        new_y = self.y + self.vy * time.dt
        # if would go below ground, clamp to ground
        below_key = (int(round(self.x)), int(round(new_y - 0.51)), int(round(self.z)))
        if new_y <= 0.5 or world.has_voxel_at_key(below_key):
            # land to nearest cell
            landed_y = max(0, int(round(new_y - 0.5)))
            # snap to cell center (origin_y=0.5)
            self.y = landed_y + 0.5
            # convert back to static voxel
            world.place_static(Vec3(int(round(self.x)), int(round(self.y-0.5)), int(round(self.z))), self.kind)
            destroy(self)
            return
        # continue falling
        self.y = new_y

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
                    world.place_static(Vec3(wx,y,wz), t)

class World(Entity):
    def __init__(self, player, dev=True):
        super().__init__()
        self.chunks = {}; self.player = player
        self.load_radius = 1 if dev else 0
        self.current_kind_index = 0
        self.autogen_enabled = True
        self.voxel_map = {}  # (x,y,z) -> Voxel
        self.all_blocks_fall = False  # toggled by V
    # --- registry helpers ---
    def register_voxel(self, v: Voxel):
        self.voxel_map[key_from_vec3(v.position)] = v
    def unregister_voxel(self, v: Voxel):
        self.voxel_map.pop(key_from_vec3(v.position), None)
    def has_voxel_at_key(self, k): return k in self.voxel_map
    def get_voxel_at(self, pos: Vec3):
        return self.voxel_map.get(key_from_vec3(pos))
    def place_static(self, pos: Vec3, kind: str):
        # Don't double-place
        if self.get_voxel_at(pos): return
        Voxel(position=pos, kind=kind)
    # --- selection ---
    @property
    def current_kind(self): return BLOCK_ORDER[self.current_kind_index]
    def cycle_kind(self, step): self.current_kind_index = (self.current_kind_index + step) % len(BLOCK_ORDER)
    def set_kind_by_number(self, n):
        if 1 <= n <= len(BLOCK_ORDER): self.current_kind_index = n-1
    # --- world gen ---
    def update_chunks(self):
        if not self.autogen_enabled: return
        cx, cz = int(self.player.x)//CHUNK_SIZE, int(self.player.z)//CHUNK_SIZE
        for x in range(cx-self.load_radius, cx+self.load_radius+1):
            for z in range(cz-self.load_radius, cz+self.load_radius+1):
                k=(x,z)
                if k not in self.chunks:
                    self.chunks[k] = Chunk(self, Vec3(x*CHUNK_SIZE,0,z*CHUNK_SIZE))
    # --- gravity logic ---
    def is_supported(self, pos: Vec3):
        if pos.y <= 0: return True
        below = Vec3(pos.x, pos.y-1, pos.z)
        return self.get_voxel_at(below) is not None
    def eligible_to_fall(self, v: Voxel):
        if v.kind == 'sand': return True
        return self.all_blocks_fall
    def try_start_fall(self, v: Voxel):
        if not self.eligible_to_fall(v): return
        if self.is_supported(v.position): return
        # start falling: remove from registry, spawn FallingVoxel
        self.unregister_voxel(v)
        pos = Vec3(int(round(v.x)), int(round(v.y)), int(round(v.z)))
        kind = v.kind
        destroy(v)
        fv = FallingVoxel(position=(pos.x+0.0, pos.y+0.5, pos.z+0.0), kind=kind)
        self.fallers.append(fv)
    def trigger_column_fall(self, x:int, y_start:int, z:int, limit=40):
        """After a block is removed at (x, y_start-1, z), check blocks above."""
        for dy in range(0, limit):
            pos = Vec3(x, y_start+dy, z)
            v = self.get_voxel_at(pos)
            if not v: 
                # keep scanning up a bit more; but if we encounter empty 6 in a row, stop
                continue
            self.try_start_fall(v)
    def rescan_nearby(self, center: Vec3, radius=6):
        """Scan a small cube around player for unsupported eligible blocks."""
        cx, cy, cz = int(center.x), int(center.y), int(center.z)
        for x in range(cx-radius, cx+radius+1):
            for y in range(max(0, cy-radius), cy+radius+1):
                for z in range(cz-radius, cz+radius+1):
                    v = self.get_voxel_at(Vec3(x,y,z))
                    if v: self.try_start_fall(v)

world = World(player=None, dev=True)  # temporary; will reset after app init

# ---------- Scene ----------
app = Ursina()

sun = DirectionalLight(); sun.look_at(Vec3(2,-3,-2)); sun.color=color.rgb(255,240,220)
sky = Sky(); sky.color=color.rgb(135,206,235)
ambient = AmbientLight(); ambient.color=color.rgba(200,200,200,160)

ground_tex = BLOCK_TEXTURES['grass'] or 'assets/grass_block.png'
ground_col = color.white if BLOCK_TEXTURES['grass'] else FALLBACK_COLORS['grass']
ground = Entity(model='quad', rotation_x=-90, scale=256, y=0, texture=ground_tex,
                color=ground_col, collider='box')

player = FirstPersonController()
player.gravity = 0.5
player.cursor.visible = False
player.position = Vec3(0, 20, 0)

# rebind world with real player
world = World(player, dev=True)
world.fallers = []  # active FallingVoxel list
window.fps_counter.enabled=True

# ---------- Day/Night (simple keep from v14) ----------
day_enabled = True
day_speed = 0.02
time01 = 0.5
def set_time01(t):
    global time01
    time01 = t % 1.0
    angle = (time01 * 360) - 90
    sun.look_at(Vec3(0, -1, 0)); sun.rotation_x = angle
    if 0.2 < time01 < 0.8:
        k = abs(time01-0.5)/0.3
        sun.color = color.rgb(255, 240-int(40*k), 220-int(60*k))
        ambient.color = color.rgba(210,210,210,170); sky.color = color.rgb(135,206,235)
    else:
        sun.color = color.rgb(60, 70, 120)
        ambient.color = color.rgba(120,120,150,140); sky.color = color.rgb(15,25,45)
set_time01(time01)

# ---------- UI ----------
hud_title = Text(text='當前方塊：草地', position=(-0.5, 0.45), scale=2, parent=camera.ui)
hud_help  = Text(
    text='1草 2石 3磚 4木 5沙 6玻璃 7水｜左破壞 右放置｜F1~F5存 F6~F10讀｜V所有掉落 B重掃描｜K日夜 O慢 P快 T切換 | M靜音',
    position=(-0.5,0.40), scale=0.95, parent=camera.ui
)
toast = Text(text='', origin=(0,0), position=(0, -0.43), parent=camera.ui, scale=1.0, color=color.azure)
clock_text = Text(text='Time: 12:00', origin=(0,0), position=(0.35,0.43), parent=camera.ui, scale=1.0)

def show_toast(msg, seconds=1.5):
    toast.text = msg
    def _clear(): toast.text = ''
    invoke(_clear, delay=seconds)

def refresh_hud():
    names = {'grass':'草地','stone':'石頭','brick':'磚塊','wood':'木頭','sand':'沙子','glass':'玻璃','water':'水'}
    hud_title.text = f'當前方塊：{names.get(world.current_kind, world.current_kind)}'
refresh_hud()

# ---------- Save/Load ----------
def slot_path(slot:int) -> Path: return (BASE_DIR / 'saves' / f'world_slot{slot}.json')
def get_all_voxels(): return list(world.voxel_map.values())
def save_to_slot(slot:int):
    voxels = get_all_voxels()
    data = {'version': 4, 'time': time.time(), 'slot': slot,
            'voxels': [{'x': int(v.x), 'y': int(v.y), 'z': int(v.z), 'kind': v.kind} for v in voxels]}
    path = slot_path(slot); path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    show_toast(f'已存到槽 {slot}（{len(voxels)} 塊）')
def clear_voxels():
    for v in list(world.voxel_map.values()): destroy(v)
    world.voxel_map.clear(); world.chunks.clear()
def load_from_slot(slot:int):
    path = slot_path(slot)
    if not path.exists(): show_toast(f'槽 {slot} 尚無存檔'); return
    try:
        data = json.loads(path.read_text('utf-8'))
    except Exception as e:
        show_toast(f'讀檔錯誤：{e}'); return
    clear_voxels()
    vox = data.get('voxels', [])
    for it in vox: world.place_static(Vec3(it['x'], it['y'], it['z']), it.get('kind','grass'))
    world.autogen_enabled = False
    if vox:
        maxy = max(it['y'] for it in vox); player.position = Vec3(0, maxy + 3, 0)
    show_toast(f'已從槽 {slot} 載入（{len(vox)} 塊）')

# ---------- Input ----------
def input(key):
    global _use_shader, day_enabled, day_speed, _sfx_muted, time01

    # 選方塊
    if key in tuple(str(i) for i in range(1,8)):
        world.set_kind_by_number(int(key)); refresh_hud()
    if key == 'scroll up': world.cycle_kind(+1); refresh_hud()
    if key == 'scroll down': world.cycle_kind(-1); refresh_hud()

    # 互動 + SFX + gravity trigger
    if key == 'left mouse down':
        e = mouse.hovered_entity
        if e and getattr(e, 'is_voxel', False):
            # remove and check gravity above
            pos = Vec3(int(round(e.x)), int(round(e.y)), int(round(e.z)))
            world.unregister_voxel(e); destroy(e); play_sfx(SFX_BREAK)
            world.trigger_column_fall(pos.x, pos.y+1, pos.z, limit=48)
    if key == 'right mouse down':
        e = mouse.hovered_entity
        if e and hasattr(mouse, 'normal'):
            place_pos = e.position + mouse.normal
            place_cell = Vec3(int(round(place_pos.x)), int(round(place_pos.y)), int(round(place_pos.z)))
            if distance(place_pos, player.position) > 1.5 and not world.get_voxel_at(place_cell):
                world.place_static(place_cell, world.current_kind); play_sfx(SFX_PLACE)
                # 放方塊不需要觸發上方掉落，但若是支撐住落下的，會自然在 update 中停止

    # 存/讀槽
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

    # 切換「所有方塊都會掉落」
    if key == 'v':
        world.all_blocks_fall = not world.all_blocks_fall
        show_toast(f'所有方塊掉落：{"開" if world.all_blocks_fall else "關"}')

    # 重新掃描附近懸空方塊
    if key == 'b':
        world.rescan_nearby(player.position, radius=6)
        show_toast('已掃描附近懸空方塊')

    # Mute
    if key == 'm':
        _sfx_muted = not _sfx_muted
        show_toast(f'音效：{"靜音" if _sfx_muted else "開啟"}')

    # Day/Night
    if key == 'k':
        day_enabled = not day_enabled; show_toast(f'日夜循環：{"開" if day_enabled else "關"}')
    if key == 'o':
        day_speed = max(0.001, day_speed * 0.5); show_toast(f'日夜速度：{day_speed:.3f}')
    if key == 'p':
        day_speed = min(0.2, day_speed * 2.0); show_toast(f'日夜速度：{day_speed:.3f}')
    if key == 't':
        time01 = 0.5 if time01 < 0.5 else 0.0; set_time01(time01)

# ---------- Update ----------
def update():
    world.update_chunks()
    # update fallers
    if hasattr(world, 'fallers'):
        for fv in list(world.fallers):
            if fv and getattr(fv, 'is_falling', False):
                fv.step()
            else:
                world.fallers.remove(fv)
    # day-night
    if 'day_enabled' in globals() and day_enabled:
        global time01
        set_time01(time01 + 0.02 * time.dt)

app.run()
