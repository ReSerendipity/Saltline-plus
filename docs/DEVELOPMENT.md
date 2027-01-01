# Saltline Plus 开发与改模说明

本文面向本地开发与二次修改。游戏源码位于 `src/`，构建产物为 `dist/Saltline.html`；除构建生成物外，仓库不使用 npm 依赖。

## 1. 目录职责

```text
Saltline-plus/
├─ index.html                 # 浏览器入口，重定向到 dist/Saltline.html
├─ src/
│  ├─ shell.html              # HTML/CSS、启动页、HUD 骨架、构建占位符
│  ├─ i18n.js                 # i18n 运行时、四语基础字典、DOM 翻译与语言持久化
│  ├─ i18n/                   # 增量 JSON 字典，构建时按语言浅合并
│  │  ├─ emp.json
│  │  ├─ smoke.json
│  │  ├─ support.json
│  │  ├─ announce.json
│  │  └─ controls.json
│  ├─ vendor/three.min.js     # three.js 压缩片段（仅 UUID 生成 vo() 改用 CSPRNG，见职责要点）
│  ├─ game.js                 # 游戏主逻辑：模块、启动、主循环、敌人、武器、任务流
│  └─ gadgets/                # 道具系统：core + 各道具定义
│     ├─ core.js
│     ├─ emp.js
│     ├─ smoke.js
│     └─ support.js
├─ build.mjs                  # 将 src/ 拼接为单文件 dist/Saltline.html
├─ verify.mjs                 # Node 静态验收与构建产物一致性检查
├─ tools/                     # 本地服务器、浏览器回归脚本、历史补丁脚本
└─ dist/
   └─ Saltline.html           # 生成物，可直接游玩；不要手改
```

职责要点：

- `src/shell.html` 只保留页面结构、样式和四个构建占位符；游戏 DOM 大多由 `src/game.js` 动态创建。
- `src/i18n.js` 提供 `window.I18N`，负责语言识别、`I18N.t()`、DOM 翻译、语言按钮和 `saltline.lang` 持久化。
- `src/i18n/*.json` 是增量词典，用于道具、公告和控制说明；英文回退为键名本身。
- `src/vendor/three.min.js` 与 `src/game.js` 必须按原顺序拼接，二者共同构成主 IIFE。
- `src/vendor/three.min.js` 除一处安全补丁外保持上游压缩产物原样：内部 UUID 生成函数 `vo()`（`MathUtils.generateUUID`）原本用 `Math.random()` 拼接 v4 UUID，现改为 `crypto.getRandomValues(new Uint8Array(16))` 并设置 version/variant 位，输出格式不变。这是 CodeQL `js/insecure-randomness` 12 条告警的根因；其余 `Math.random()`（向量/四元数随机采样等非安全用途）未改动。同步 `dist/Saltline.html` 必须重新执行 `node build.mjs`。
- `src/game.js` 是压缩/美化后的大文件，包含模块工厂、`QC()` 启动流程、`setAnimationLoop` 主循环、敌人对象池、武器 profile 和任务状态机。
- `src/gadgets/*.js` 在主 IIFE 之后执行，通过 `window.__G` 和 `window.SaltlineGadgets` 接入游戏。
- `tools/patch-game.mjs`、`tools/patch-phase05.mjs` 是历史一次性补丁脚本，不是正常构建流程；源码已包含这些修改时不要重复运行。

## 2. 构建与浏览器入口顺序

### 2.1 `build.mjs` 的占位符拼接顺序

`src/shell.html` 末尾有两个脚本容器：

```html
<script id="i18n-runtime">/*__I18N__*/</script>
<script>/*__VENDOR__*/ /*__GAME__*/ /*__GADGETS__*/</script>
```

构建顺序固定为：

1. 读取 `src/i18n.js`。
2. 按 `emp.json` → `smoke.json` → `support.json` → `announce.json` → `controls.json` 的顺序读取 JSON，按语言浅合并；后读取的同名键覆盖先读取的键。
3. 将 `__I18N__` 替换为 `i18n.js + i18nMerge`。
4. 将 `__VENDOR__` 替换为 `src/vendor/three.min.js`。
5. 将 `__GAME__` 替换为 `src/game.js`。
6. 将 `__GADGETS__` 替换为 `core.js` → `emp.js` → `smoke.js` → `support.js`，文件之间用 `\n;\n` 连接。
7. 检查是否仍有未解析占位符，然后写入 `dist/Saltline.html` 并输出大小与 SHA-256。

所有替换都使用回调函数形式，避免替换内容中的 `$&`、`$'` 等被当作替换模式。新增道具文件时，必须同步 `build.mjs` 的 `gadgetFiles`；新增词典文件时，必须同步 JSON 读取列表。

### 2.2 浏览器入口与 `QC()` 初始化顺序

浏览器访问 `index.html` 后会重定向到 `dist/Saltline.html`。单文件页面中的执行顺序为：

1. `i18n-runtime` 脚本执行：识别语言、建立 `window.I18N`，并在 `DOMContentLoaded` 后翻译页面、绑定语言按钮、安装 `MutationObserver`。
2. 主脚本按 `vendor → game → gadgets` 执行。
3. `game.js` 先注册错误钩子和 `window.__frames`、`window.__ready`、`window.__fatal`、`window.__errors`，然后调用 `QC()`。
4. `QC()` 解析 URL 参数，创建初始上下文 `G`：`THREE`、`params`、`events`、`rng`、`time`、`quality`，并立即挂到 `window.__G`。
5. 普通游戏路径的模块初始化顺序为：

```text
render
→ 绑定 renderer / scene / camera / viewCamera
→ mats
→ physics
→ props
→ input
→ level
→ backdrop
→ ground
→ physics.build()
→ fx
→ audio
→ player
→ combat
→ weapon
→ enemies
→ hud
→ game
→ render.onLevelReady()
→ 可选 autostart
→ 隐藏启动页
→ setAnimationLoop
```

模块通过工厂对象注册，常见形式为 `{ create, showcase }`；`gM` 保存各模块的 showcase 入口，`dr` 保存失败时的 stub 回退。`?show=<模块名>` 会进入 showcase 路径，使用 stub 关卡和简化模块，不是正常任务入口。

### 2.3 `setAnimationLoop` 更新顺序

每帧顺序如下：

1. 计算真实帧间隔，`dt` 默认限制为 `0.05`；可用 `?dt=` 覆盖。
2. 更新 `G.time.dt/t/real/frame`。
3. `input.update(dt)`：汇总键鼠、触屏、手柄输入。
4. `game.update(dt)`：推进标题、intro、playing、paused、dead、complete 状态机。
5. showcase 路径额外执行 `showcaseInfo.update(dt)`。
6. 当本帧需要推进玩法时，依次执行 `player.update` → `weapon.update` → `enemies.update`。
7. 更新武器潮湿度。
8. 非暂停时依次执行 `fx` → `ground` → `level` → `backdrop` → `mats`。
9. 执行 `audio.update` → `hud.update`。
10. 应用截图相机覆盖，执行可选 bench 统计。
11. `render.frame(dt)`。
12. 调用 `input.endFrame()`。
13. 增加 `window.__frames`，第 2 帧将 `window.__ready` 设为 `true`。

`gadgets/core.js` 不会直接进入主循环。它在主脚本之后每 60ms 轮询一次 `window.__G`，直到 `input/events/hud/enemies/game/time` 就绪，然后：

- 挂载 `G.gadgets` 和 `G.smokes`；
- 订阅 `objective:done`，每次切断中继补充 1 次道具充能；
- 包装 `G.input.endFrame`：先执行道具 `state.update(dt)`，再调用原始 `endFrame()` 清除 pressed/look 状态；
- 绑定 `1/2/3` 槽位选择。

因此道具的逐帧回调发生在渲染之后、输入状态清理之前。

### 2.4 任务流与武器接口速查

任务状态机由 `game.js` 的 `mM()` 创建：

```text
title → intro → playing → complete
                  ├─ paused
                  └─ dead → retry
```

- Deploy、Restart、Retry、Redeploy 都会重新进入初始化流程并重置任务、玩家、武器和敌人状态；道具充能、烟幕与诱饵的跨局重置当前尚未实现，见 `docs/REVIEW-2026-11-28.md` 的 P1-01。
- 在中继附近按住交互键会积累切断进度；达到 100% 后触发 `objective:done`。
- 每切断一条中继，`objective:done` 触发道具补给，同时按 `cut - 1` 从波次表排队一波敌人。
- 三条中继全部切断后进入追猎阶段，并开放撤离点；抵达撤离点后进入 `complete`。

武器由 `WPRF_` profile 数组定义，当前包含 PAC-9 与 BREACH-12。常用接口为 `G.weapon.switchTo(index)`、`reloadNow()`、`addAmmo(n)`，状态字段包括 `ammo`、`reserve`、`magSize`、`active`、`profiles`、`state`。开火会发出 `weapon:fire` 事件，载荷包含 `weapon`、`pellets`、`origin`、`dir`、`muzzle` 等。

## 3. 运行、构建与测试命令

### 3.1 前置条件

- Node.js 18+。
- 浏览器回归脚本需要 Python 3 和 Playwright Python 包。
- 脚本使用系统 Chrome，默认路径为 `C:\Program Files\Google\Chrome\Application\chrome.exe`，并启用 SwiftShader/WebGL 参数。
- 仓库当前没有 `package.json`、`package-lock.json` 或 `requirements.txt`，不需要运行 `npm install`。

首次使用 Python 浏览器脚本时安装 Playwright 包即可；由于脚本直接启动系统 Chrome，不需要额外下载 Playwright Chromium：

```bash
python -m pip install playwright
```

如果系统 Chrome 不在上述路径，需要修改对应 `tools/verify-*.py` 中的 `executable_path`。

### 3.2 构建与静态验收

在仓库根目录执行：

```bash
node build.mjs
node verify.mjs
```

`node build.mjs` 生成 `dist/Saltline.html`；`node verify.mjs` 检查源文件可解析性、占位符、道具接口、i18n、dist 大小，以及 dist 主脚本是否与 `vendor + game + gadgets` 字节级一致。

### 3.3 本地运行

```bash
node tools/serve.mjs dist 8766
```

然后打开：

```text
http://127.0.0.1:8766/Saltline.html
```

`tools/serve.mjs` 只监听 `127.0.0.1`，适合本机验收。

### 3.4 浏览器回归脚本

除 `verify-phase3b.py` 使用 8767 外，其余脚本默认使用 8766：

| 脚本 | 端口 | 主要覆盖 |
|---|---:|---|
| `tools/verify-stage0.py` | 8766 | 启动、道具 HUD、右键瞄准、槽位选择 |
| `tools/verify-stage0.5.py` | 8766 | EMP 眩晕、烟幕遮挡视线 |
| `tools/verify-stage0.6.py` | 8766 | `ctx.point`、`ctx.dir`、`def.update` |
| `tools/verify-stage1.py` | 8766 | EMP、烟幕、诱饵、弹药、医疗 |
| `tools/verify-phase3a.py` | 8766 | 盾犬装甲、维修机治疗 |
| `tools/verify-phase3b.py` | 8767 | 固定炮塔、预警开火、装甲/弱点、EMP、回收 |
| `tools/verify-phase3c.py` | 8766 | BREACH-12 切换、独立弹药、6 弹丸、换弹、HUD |
| `tools/verify-difficulty.py` | 8766 | classic/hardened 波次聚合与设置按钮 |
| `tools/verify-loop.py` | 8766 | 3 中继 → 撤离 → complete |

常用命令：

```bash
python tools/verify-difficulty.py
python tools/verify-loop.py
```

`verify-phase3b.py` 固定访问 8767，因此需要同时启动两个端口。在两个终端分别执行：

```bash
node tools/serve.mjs dist 8766
node tools/serve.mjs dist 8767
```

Git Bash 也可以用一行启动：

```bash
node tools/serve.mjs dist 8766 & node tools/serve.mjs dist 8767
```

然后运行：

```bash
python tools/verify-phase3b.py
```

## 4. 难度曲线

### 4.1 默认值、设置页与会话覆盖

- 默认难度为 `classic`，定义在 `game.js` 的 `XC.difficulty`。
- 设置页切换会更新内存中的 `settings.difficulty` 并写入 `localStorage["saltline.settings.v1"]`。
- 当前局使用 `game.run.difficulty`，它在每局初始化时从 `settings.difficulty` 复制。设置页切换只影响下一次 Deploy、Restart、Retry 或 Redeploy，不会改变正在进行的任务。
- URL 参数 `?difficulty=classic` 或 `?difficulty=hardened` 会在读取存储设置后覆盖当前会话难度；该覆盖优先于 localStorage。
- 无效的难度值会被忽略并回退到已存储值或默认值。

示例：

```text
Saltline.html?autostart=1&difficulty=classic
Saltline.html?autostart=1&difficulty=hardened
```

### 4.2 固定 seed 回放

- 全局随机数：`G.rng = il(+(params.seed || 4207))`。
- 敌人模块另有独立随机数：`params.eseed || 9001`。
- 复现波次和刷点分布时，保持 URL、`seed`、`eseed`、难度和脚本化操作一致。

示例：

```text
Saltline.html?autostart=1&seed=4207&eseed=9001&difficulty=classic
Saltline.html?autostart=1&seed=4207&eseed=9001&difficulty=hardened
```

`tools/verify-difficulty.py` 使用固定 `seed=4207`，通过 `G.game.debugCut()` 切断三条中继，再聚合 `G.game.run.queue`，用于稳定比较两套波次表。固定 seed 可复现随机序列，但真实游玩中的输入和帧时序仍会影响过程。

### 4.3 波次表位置

两套波次表都位于 `game.js` 的 `Yi` 配置对象中：

- `Yi.waves`：classic。
- `Yi.hardenedWaves`：hardened。

波次生成函数 `F()` 根据 `game.run.difficulty` 选择表，并使用 `cut - 1` 索引；超出表长度时取最后一波。每波字段为 `gull`、`hound`、`shield`、`support`。`shield` 以 `hound + { shield: true }` 形式加入，`support` 以 `gull + { support: true }` 形式加入。巡逻数量和固定炮塔位置分别由 `Yi.patrol`、`Yi.turrets` 控制。

## 5. 新增道具接入点

### 5.1 注册 `def`

在 `src/gadgets/core.js` 加载后调用 `window.SaltlineGadgets.register(def)`。字段约定：

| 字段 | 说明 |
|---|---|
| `id` | 唯一字符串，如 `"emp"` |
| `slot` | `0/1/2`，对应按键 `1/2/3` |
| `charges` | 初始充能，也是补给上限 |
| `cooldown` | 使用后的冷却秒数 |
| `nameKey` | i18n 键；英文直接回退为键名 |
| `icon` | 图标占位文本 |
| `use(G, ctx)` | 使用回调；返回 `false` 表示不消耗充能，其他返回值表示消耗 |
| `update(G, dt, state)` | 可选逐帧回调 |

`ctx` 包含 `time`、`player`、`from`、`point`、`dir`。`point` 为准星射线 20m 内命中点，否则为视线前方 20m；`dir` 为视线单位向量。

### 5.2 可使用的 `G` 上下文接口

常用接口包括：

- `G.THREE`、`G.camera`、`G.player`、`G.time`、`G.params`；
- `G.physics.raycast()`、`G.physics.lineOfSight()`、`G.physics.groundHeight()`；
- `G.enemies.list/spawn/alert/aliveCount/clear`；
- `G.combat.emp/explode/playerShot/enemyShot`；
- `G.weapon.addAmmo/switchTo/reloadNow` 及当前武器状态；
- `G.fx`、`G.render.lightPool`、`G.audio`、`G.hud`；
- `G.events.on/emit`、`G.input`、`G.game`、`G.smokes`、`G.gadgets`。

新增瞬态共享数据时，优先放到 `G` 上并由道具自身或 `core.js` 统一清理；不要依赖页面重载。

### 5.3 i18n JSON 合并

在 `src/i18n/*.json` 中为 `zh`、`ja`、`ko` 增加对应键。`en` 不需要词条，缺失时显示键名。若新增 JSON 文件：

1. 将文件加入 `build.mjs` 的 JSON 读取列表；
2. 注意合并顺序，后文件同名键会覆盖先文件；
3. 若新键用于 HUD 或动态文本，确认 `I18N.t()` 能取到；
4. 在 `verify.mjs` 的 i18n 检查中补充新键或新语言覆盖。

### 5.4 新增文件时的同步点

如果新增 `src/gadgets/xxx.js`，必须同步：

- `build.mjs` 的 `gadgetFiles`；
- `verify.mjs` 的 `node --check` 源文件列表；
- `verify.mjs` 中 dist 主脚本期望拼接顺序；
- `verify.mjs` 的初始充能、def ID、i18n 等硬编码检查。

即使只是扩展现有文件，也应根据需要更新 `verify.mjs`，避免新道具未被静态验收覆盖。

### 5.5 测试建议

- 运行 `node build.mjs` 和 `node verify.mjs`。
- 浏览器中验证注册成功、槽位显示、`1/2/3` 选择、`Q` 使用、充能扣除、冷却和补给上限。
- 验证 `use()` 返回 `false` 时不扣次数，成功路径只扣一次。
- 验证 `objective:done` 后补充不超过初始上限。
- 验证 `def.update()` 每帧被调用，重开任务后瞬态状态正确清理。
- 检查四语文本、HUD 提示和 `window.__errors`。

## 6. 新增敌人接入点

### 6.1 工厂函数与对象池

现有敌人工厂：

- `Q_()`：`gull`；
- `iM()`：`hound`；
- `TV()`：`turret`。

`Em()` 创建敌人模块时，会预分配 `d`、`v`、`TRT_pool` 三个对象池，并把每个敌人的 `rig.group` 加入场景。新增敌人时应：

1. 编写工厂函数，返回完整敌人对象；
2. 在 `Em()` 中增加对应池和预分配循环；
3. 将实例的 `rig.group` 加入敌人根节点；
4. 在 `U.spawn()` 的类型分派中加入新类型；
5. 在 `U.clear()` 中停用并清理新池；
6. 在 `U.debug` 中按需暴露新池，便于浏览器测试。

### 6.2 `spawn` 类型分派

`enemies.spawn(type, pos, opts)` 当前按 `gull`、`hound`、`turret` 选择对象池。新增类型必须增加分派分支；否则会返回 `null`。对象池耗尽时会返回 `null`，任务队列会重试，但连续失败 6 次后当前实现会丢弃该项，见审计报告 P1-03。

### 6.3 敌人对象契约

| 方法/字段 | 契约 |
|---|---|
| `_activate(pos, opts)` | 设置 `active/alive/hp/pos`，解析 `opts`，重置全部瞬态状态，恢复模型、音效循环和可见性 |
| `_deactivate()` | 设置非活跃、隐藏模型、释放 token、停止音效循环；列表移除由 `retire()` 完成 |
| `_update(dt)` | 存活时执行眩晕短路、AI、移动和攻击；死亡时推进残骸并最终 `retire()` |
| `_raycast(origin, dir, maxDist, hit)` | 命中时写入 `hit.dist/point/normal/enemy/part` 并返回 `true` |
| `damage(amount, point, dir, part)` | 处理装甲/弱点、命中事件和死亡；返回是否本次造成击杀 |
| 通用字段 | `id/type/pos/alive/active/hp/passive/mode/los/seeT/noSeeT/senseT/exposure/modeT/hasToken/lastKnown/sensor/fwd` 等会被管理器或道具读取 |

敌人管理器会调用 `think()`、`rally()`、`alert()`、`raycast()`、`aliveCount()`；新类型应兼容这些公共字段。炮塔等不参与普通 AI 的类型，也应保持 `passive`、`mode`、`pos` 等字段可用。

### 6.4 必须重置所有瞬态字段

对象池会复用实例，`_activate()` 必须把上一次运行留下的状态全部重置，尤其要显式写入：

```js
enemy.stunT = 0;
```

不能依赖 `gadgets/core.js` 事后补字段。否则 EMP 眩晕可能跨生成保留。还应重置：

- 生命、位置、速度、朝向、家园点、目标点；
- AI 模式、感知计时、暴露度、token；
- 攻击状态、冷却、开火计时、弹丸计数；
- 死亡计时、残骸/下沉状态；
- 路径、航点、等待/卡住计时；
- 护盾、支援、视觉材质、模型旋转和缩放；
- 音效循环引用；
- 所有新增的瞬态数组、标记和计时器。

### 6.5 关卡刷点与波次表

- 普通刷点位于关卡数据返回的 `enemySpawns`，条目形如 `{ pos, zone, type: "ground" | "air" }`。
- 任务流中 `gull` 使用 `air` 刷点，`hound` 使用 `ground` 刷点；新增敌人类型时需同步 `N()` 的类型映射。
- 固定位置敌人参考 `Yi.turrets` 和任务初始化函数 `ie()`。
- 波次表位于 `Yi.waves` 与 `Yi.hardenedWaves`；新增数量字段时，还需扩展 `F()` 的队列构造逻辑。
- 若新增类似 `shield`、`support` 的选项，需在 `F()` 中写入 `opts`，并在工厂 `_activate()` 中消费。

### 6.6 测试建议

- 验证生成、激活、停用、再次复用时所有字段归零，特别是 `stunT`。
- 验证对象池耗尽、尸体回收和 `clear()` 后无残留。
- 验证 `_raycast()` 的 body/weak 部件和命中距离。
- 验证 `damage()` 的正面装甲、背面、弱点和击杀事件。
- 验证死亡残骸结束后从 `enemies.list` 移除。
- 验证 EMP 眩晕期间不移动、不转向、不开火，结束后恢复。
- 验证烟幕视线遮挡、波次表计入和关卡刷点可用。
- 检查 `window.__errors` 与相关 `enemy:*` 事件。

## 7. 生成物与存档边界

- `dist/Saltline.html` 是 `node build.mjs` 的生成物，不要手工编辑；手动修改会在下一次构建时被覆盖。
- 当前没有游戏进度存档，不保存关卡进度、玩家位置、生命、弹药、道具充能、击杀数或任务状态。
- `localStorage` 只保存两类数据：
  - `saltline.settings.v1`：画质、灵敏度、音量、FOV、难度等设置；
  - `saltline.lang`：界面语言。
- Deploy、Restart、Retry、Redeploy 都会创建新一局；刷新页面也会从标题或新局开始，而不是恢复上次任务。
