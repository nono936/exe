# ------------------------
# 💡 專案執行說明
# ------------------------
# Step 1: 建立虛擬環境（第一次使用）
#     python -m venv venv
# Step 2: 啟動虛擬環境（每次使用前）
#     .\venv\Scripts\activate
# Step 3: 安裝依賴套件
#     pip install ursina noise numpy
# Step 4: 執行主程式
#     python minecraft_clone.py
# （可選）建立 requirements.txt 以便重建環境：
#     pip freeze > requirements.txt

import sys
import argparse
import logging
logging.basicConfig(level=logging.DEBUG)

from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
import noise
import json
import os
import numpy as np

# 設定參數
CHUNK_SIZE = 16
CHUNK_HEIGHT = 32
BLOCK_TEXTURES = {
    'grass': 'assets/grass_block.png',
    'stone': 'assets/stone_block.png',
    'brick': 'assets/brick_block.png'
}

# 建立地形高度（含生物群系判定）
def biome_height(x, z):
    moisture = noise.pnoise2(x * 0.03, z * 0.03, octaves=3)
    elevation = noise.pnoise2(x * 0.1, z * 0.1, octaves=4)
    if moisture < 0.3:
        block_type = 'stone'
        height = elevation * 2 + 5   # 降低初始地形高度
    elif moisture < 0.6:
        block_type = 'grass'
        height = elevation * 3 + 8
    else:
        block_type = 'brick'
        height = elevation * 4 + 10
    return int(height), block_type

# 單一方塊
class Voxel(Button):
    drops = {'stone': 'cobblestone', 'grass': 'dirt', 'brick': 'brick'}  # 模擬掉落物
    def __init__(self, position=(0,0,0), texture='grass'):
        super().__init__(
            parent=scene,
            position=position,
            model='cube',
            origin_y=0.5,
            texture=BLOCK_TEXTURES[texture],
            color=color.hsv(0,0,random.uniform(0.9,1.0)),
            scale=1
        )
        self.block_type = texture

    def input(self, key):
        if self.hovered:
            if key == 'right mouse down':
                Voxel(position=self.position + mouse.normal, texture=World.current_block)
            if key == 'left mouse down':
                destroy(self)
                drop = self.drops.get(self.block_type, None)
                if drop:
                    print(f'🎁 掉落物獲得：{drop}')  # 可改成背包加入邏輯

# 區塊系統
class Chunk(Entity):
    def __init__(self, world, position):
        super().__init__()
        self.world = world
        self.position = position
        self.blocks = {}
        logging.debug(f"Generating chunk at position {self.position}")
        self.generate()

    def generate(self):
        for x in range(CHUNK_SIZE):
            for z in range(CHUNK_SIZE):
                world_x = int(self.position.x + x)
                world_z = int(self.position.z + z)
                height, block_type = biome_height(world_x, world_z)
                for y in range(height):
                    pos = Vec3(world_x, y, world_z)
                    voxel = Voxel(position=pos, texture=block_type)
                    self.blocks[(world_x, y, world_z)] = voxel

# 世界
class World(Entity):
    current_block = 'grass'

    def __init__(self, player):
        super().__init__()
        self.chunks = {}
        self.player = player
        self.load_radius = 0  # ⚠️ 為避免初始載入過重造成凍結，先設為 0，可用 dev 模式再調整  # 降低初始 chunk 載入數量
        self.voxels = {}
        logging.debug("World initialized.")

    def update(self):
        chunk_x = int(self.player.x) // CHUNK_SIZE
        chunk_z = int(self.player.z) // CHUNK_SIZE
        logging.debug(f"Player is in chunk ({chunk_x}, {chunk_z})")

        for x in range(chunk_x - self.load_radius, chunk_x + self.load_radius + 1):
            for z in range(chunk_z - self.load_radius, chunk_z + self.load_radius + 1):
                key = (x, z)
                if key not in self.chunks:
                    logging.debug(f"Loading chunk: {key}")
                    self.chunks[key] = Chunk(self, Vec3(x * CHUNK_SIZE, 0, z * CHUNK_SIZE))
                    self.voxels.update(self.chunks[key].blocks)

        to_remove = []
        for (x, z), chunk in self.chunks.items():
            if abs(x - chunk_x) > self.load_radius or abs(z - chunk_z) > self.load_radius:
                destroy(chunk)
                to_remove.append((x, z))

        for key in to_remove:
            logging.debug(f"Unloading chunk: {key}")
            del self.chunks[key]

    def save_world(self, filename='save.json'):
        data = {str(pos): block.block_type for pos, block in self.voxels.items() if block}
        with open(filename, 'w') as f:
            json.dump(data, f)
        logging.debug("World saved to save.json")

    def load_world(self, filename='save.json'):
        if not os.path.exists(filename): return
        with open(filename, 'r') as f:
            data = json.load(f)
        for pos_str, block_type in data.items():
            pos = eval(pos_str)
            Voxel(position=Vec3(*pos), texture=block_type)
        logging.debug("World loaded from save.json")

# ✅ 環境檢查與提示
if not hasattr(sys, 'real_prefix') and sys.base_prefix == sys.prefix:
    print("⚠️  你目前沒有啟用虛擬環境，建議使用 venv 執行此程式以避免相依問題。")
if sys.version_info < (3, 8):
    print("⚠️  建議使用 Python 3.8 ~ 3.10 執行本程式，以確保最佳相容性。")
if not os.path.exists("requirements.txt"):
    print("🔔 建議建立 requirements.txt：請執行 pip freeze > requirements.txt")

parser = argparse.ArgumentParser()
parser.add_argument('--dev', action='store_true', help='啟用開發者模式')
args = parser.parse_args()
if args.dev:
    print("🧪 開發者模式啟動中：將顯示更多 debug 資訊…")
    print("🔧 你可以在選單中即時調整世界設定，例如切換載入距離或重新載入材質。")

def developer_menu():
    print("""
🛠️ 開發者選單：
1. 顯示目前區塊數量
2. 顯示玩家座標
3. 輸出所有區塊鍵值
4. 調整 Chunk 載入範圍
5. 重新載入所有材質
6. 清除所有區塊並重新生成目前區域
7. 離開開發者選單
""")
    while True:
        choice = input("請選擇功能 [1-7]: ")
        if choice == '1':
            print(f"🔹 目前載入區塊數量：{len(world.chunks)}")
        elif choice == '2':
            print(f"📍 玩家座標：x={player.x:.2f}, y={player.y:.2f}, z={player.z:.2f}")
        elif choice == '3':
            print(f"🧱 所有區塊索引鍵：{list(world.chunks.keys())}")
        elif choice == '4':
            new_radius = input("輸入新的 chunk 載入半徑（目前為 {}）：".format(world.load_radius))
            if new_radius.isdigit():
                world.load_radius = int(new_radius)
                print(f"✅ 已更新 chunk 載入距離為 {world.load_radius}")
            else:
                print("❌ 請輸入有效的整數。")
        elif choice == '5':
            for tex in BLOCK_TEXTURES.values():
                load_texture(tex)
            print("🎨 材質已重新載入。")
        elif choice == '6':
            for chunk in world.chunks.values():
                destroy(chunk)
            world.chunks.clear()
            world.voxels.clear()
            print("🔄 所有區塊已清除，將重新生成當前位置區塊…")
            world.update()
        elif choice == '7':
            print("🚪 離開選單")
            break
        else:
            print("❌ 輸入無效，請重新輸入。")
        
if args.dev:
    print("🧪 開發者模式啟動中：將顯示更多 debug 資訊…")
    invoke(developer_menu, delay=2)  # 延遲呼叫確保初始化完成

print("[DEBUG] Ursina initializing...")
# -------- 全域控制變數區 --------
weather_enabled = False
current_weather = 'clear'
last_rain_time = 0
rain_update_timer = 0
last_lightning_time = 0
rain_logic_timer = 0           # ✅ 每秒雨滴更新計時器
lightning_timer = 0            # ✅ 閃電觸發間隔計時器

app = Ursina()

# ✅ 白天黑夜循環與天空環境
sun = DirectionalLight()
sun.look_at(Vec3(1, -1, -1))

sky = Sky()
sky.color = color.rgb(135, 206, 235)

ambient = AmbientLight()
ambient.color = color.rgba(255, 255, 255, 150)

sky_time = 0
sky_direction = 1  # 1=白天變夜晚, -1=夜晚變白天

sun_colors = [color.rgb(255, 255, 240), color.rgb(50, 50, 100)]
sky_colors = [color.rgb(135, 206, 235), color.rgb(20, 20, 35)]

def update_daylight():
    global sky_time, sky_direction
    sky_time += time.dt * sky_direction * 0.03
    sky_time = clamp(sky_time, 0, 1)

    sun.color = lerp(sun_colors[1], sun_colors[0], sky_time)
    ambient.color = color.rgba(255, 255, 255, int(100 + sky_time * 155))
    sky.color = lerp(sky_colors[1], sky_colors[0], sky_time)

    if sky_time >= 1:
        sky_direction = -1
    elif sky_time <= 0:
        sky_direction = 1

    invoke(update_daylight, delay=0.1)

invoke(update_daylight, delay=0.1)

# ✅ F1 顯示浮動選單：呼叫開發者功能視窗
from ursina.prefabs.panel import Panel
from ursina import Entity, Vec3, Mesh

floating_panel = None
floating_text = None

def toggle_debug_ui():
    global floating_panel, floating_text
    if floating_panel:
        destroy(floating_panel)
        destroy(floating_text)
        floating_panel = None
        return
    floating_panel = Panel(scale=(0.4, 0.3), position=(0.5, 0.35), model='quad', color=color.rgba(0, 0, 0, 180))
    floating_text = Text(
        text=f"""🛠️ Dev UI
區塊數量: {len(world.chunks)}
玩家座標: ({int(player.x)}, {int(player.y)}, {int(player.z)})""",
        position=(0.35, 0.48), origin=(0, 0), scale=1.5
    )

window.fps_counter.enabled = True

# 載入材質
for tex in BLOCK_TEXTURES.values():
    load_texture(tex)
print("[DEBUG] Textures loaded.")

# 玩家控制器
player = FirstPersonController()
inventory_visible = False
inventory_panel = Panel(scale=(0.6, 0.4), position=(0, 0), color=color.rgba(0,0,0,180), enabled=False)
inventory_text = Text(text='🎒 道具欄 (模擬)', parent=inventory_panel, origin=(0,0), position=(-0.25,0.15), scale=2)
player.gravity = 0.5
player.cursor.visible = False
print("[DEBUG] Player created.")

# 建立世界
world = World(player)
print("[DEBUG] World created.")

# 顯示方塊選擇
block_text = Text(text='grass', position=(-0.5, 0.45), scale=2, parent=camera.ui)

# 顯示快捷鍵提示
info_text = Text(text='按 1: 草地 2: 石頭 3: 磚塊 | 按 S: 儲存 L: 載入', position=(-0.5, 0.4), scale=1.5, parent=camera.ui)

# 載入中提示
loading_text = Text(text='⏳ 地圖載入中...', origin=(0,0), scale=2, background=True)
invoke(destroy, loading_text, delay=3)

def input(key):
    global weather_enabled
    if key == 'f1':
        toggle_debug_ui()
    elif key == 'y':
        weather_enabled = not weather_enabled
        print(f"{'🌧️ 開啟' if weather_enabled else '☀️ 關閉'} 天氣系統")


    global inventory_visible
    if key == 'f1':
        toggle_debug_ui()
    elif key == 'e':
        inventory_visible = not inventory_visible
        inventory_panel.enabled = inventory_visible
    elif key == '1':
        World.current_block = 'grass'
        block_text.text = 'grass'
    elif key == '2':
        World.current_block = 'stone'
        block_text.text = 'stone'
    elif key == '3':
        World.current_block = 'brick'
        block_text.text = 'brick'
    elif key == 's':
        world.save_world()
        print('World saved.')
    elif key == 'l':
        world.load_world()
        print('World loaded.')
    elif key == 'control + r':
        for chunk in world.chunks.values():
            destroy(chunk)
        world.chunks.clear()
        world.voxels.clear()
        print("🔁 強制重建世界中...")
        world.update()
    elif key == 't':
        place_torch(player.position)

# 移除重複 input 定義防止覆蓋

# 已整合 input 函式，這段重複定義將移除以避免錯誤

# ✅ 加入粒子雨與動態雲層特效（白天限定）
from ursina.shaders import basic_lighting_shader

def spawn_cloud():
    if sky_time > 0.6:
        cloud = Entity(model='quad', texture='white_cube', position=player.position + Vec3(random.randint(-15,15),10,random.randint(-15,15)), scale=(4,2), rotation=(90,0,0), color=color.rgba(255,255,255,90))
        cloud.animate_x(cloud.x + random.uniform(-5, 5), duration=20, loop=True)
        invoke(destroy, cloud, delay=30)
    # spawn_cloud 由 start_weather 控制，避免與世界載入衝突

# invoke(spawn_cloud, delay=5) 已移至延遲啟動函式中

rain_particles = []
MAX_RAIN_PARTICLES = 150

last_rain_time = 0

def trigger_rain():
    if sky_time < 0.3 and len(rain_particles) < MAX_RAIN_PARTICLES:
        for _ in range(5):
            drop = Entity(model='cube', color=color.cyan, scale=(0.05,0.3,0.05), 
                          position=player.position + Vec3(random.uniform(-4,4), random.uniform(4,8), random.uniform(-4,4)))
            drop.animate_y(drop.y - 5, duration=0.4, curve=curve.linear)
            invoke(destroy, drop, delay=0.4)
            rain_particles.append(drop)

# ✅ 每秒觸發一次雨（改用 update 控制）
rain_update_timer = 0


def update():
    global weather_enabled, current_weather
    global last_rain_time, rain_update_timer, last_lightning_time
    global rain_logic_timer, lightning_timer

    try:
        time_step = time.dt
        rain_update_timer += time_step
        rain_logic_timer += time_step
        lightning_timer += time_step

        # 雨滴只在特定時間內觸發
        if rain_logic_timer >= 1.0:
            rain_logic_timer = 0
            if weather_enabled and current_weather in ['rain', 'storm']:
                trigger_rain()
                last_rain_time = time.time()

        # 閃電機率觸發控制（不每幀）
        if lightning_timer >= 2.5:
            lightning_timer = 0
            if weather_enabled and current_weather == 'storm':
                spawn_lightning()

        # 每 1 秒清理一次雨滴數量（防爆）
        if rain_update_timer >= 1.0:
            rain_update_timer = 0
            rain_particles[:] = [p for p in rain_particles if p and p.alive]
            if len(rain_particles) > MAX_RAIN_PARTICLES:
                rain_particles[:] = rain_particles[-MAX_RAIN_PARTICLES:]

    except Exception as e:
        print(f"[update error] {e}")




        if len(rain_particles) > MAX_RAIN_PARTICLES:
            rain_particles[:] = rain_particles[-MAX_RAIN_PARTICLES:]

        if rain_update_timer > 0.5:
            rain_update_timer = 0

        if weather_enabled and current_weather in ['rain', 'storm']:
            if time.time() - last_rain_time > 1:
                trigger_rain()
                last_rain_time = time.time()

        if weather_enabled and current_weather == 'storm':
            spawn_lightning()
    except Exception as e:
        print(f"[update error] {e}")

    
    rain_update_timer += time.dt

    if rain_update_timer > 0.5:
        rain_particles[:] = [p for p in rain_particles if p and p.enabled]
        rain_update_timer = 0

    if sky_time < 0.3 and time.time() - last_rain_time > 1:
        trigger_rain()
        last_rain_time = time.time()

def start_weather():
    invoke(spawn_cloud, delay=1)
    # 已由 update() 控制觸發雨

invoke(start_weather, delay=4)

app.run()





def spawn_lightning():
    global last_lightning_time
    if time.time() - last_lightning_time > 5:
        if random.random() < 0.5:
            camera.shake(duration=0.3)
            print("⚡ 閃電！")
            Audio('assets/thunder.wav', autoplay=True)
            last_lightning_time = time.time()



def update_weather_cycle():
    global current_weather
    options = ['clear', 'rain', 'storm']
    current_weather = random.choice(options)
    print(f"🌤️ 天氣切換為：{current_weather}")
    invoke(update_weather_cycle, delay=90)

weather_icon = Text(text='☀️', position=(0.45, 0.45), scale=2, parent=camera.ui)

def update_weather_icon():
    icons = {'clear': '☀️', 'rain': '🌧️', 'storm': '⛈️'}
    weather_icon.text = icons.get(current_weather, '❓')
    invoke(update_weather_icon, delay=1)

invoke(update_weather_cycle, delay=5)
invoke(update_weather_icon, delay=1)
