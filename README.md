# 米家门铃AI报警

> 保存米家门铃视频 + 人脸识别 + AI分析 + 微信推送

## 背景

最近在试用 TP-Link 猫眼的 AI 分析功能，使用体验很好，它不仅仅提示是否有人，还能根据视频内容进行简短解析，比如"门口有戴红色头盔外卖员在走廊拍照后离开"。

| TP-Link 猫眼 — AI 智能分析 | 小米门铃 — 仅提醒有人 |
|:---:|:---:|
| ![TP-Link 猫眼 AI 分析](pic/20260606165928_182_31.jpg) | ![小米门铃有人提醒](pic/20260606165935_183_31.png) |

而反观小米门铃仅能提醒"是否有人"，打开基础的人脸识别功能都得收费。因此，DIY 类似功能变得非常有必要——本项目由此诞生。

**最终效果：**

| 人脸识别 + AI 分析预警 | AI 视频解读与风险判断 |
|:---:|:---:|
| ![人脸识别预警](pic/20260607202119_185_31.jpg) | ![AI 视频解读](pic/20260607202246_186_31.jpg) |

如图所示，本项目实现了与 TP-Link 猫眼相当甚至更强的预警效果：
- **左图**：准确识别外卖员和陌生人，识别风险点（如陌生人逗留、可疑行为等），并通过微信实时推送
- **右图**：准确识别出家人身份（澳哥），并附带 AI 行为分析

## 功能

1. **视频保存** — 下载米家门铃 m3u8 加密流，解密合并为 MP4
2. **人脸识别** — 基于 InsightFace (buffalo_l) 识别家人，区分陌生人
3. **AI 分析** — 调用大模型对视频抽帧进行行为分析
4. **微信推送** — 将视频和分析结果推送到微信群

## 设备支持

理论上支持所有米家猫眼摄像头，以下设备已实机测试通过：

| 设备 | 状态 |
|------|------|
| 小白智能猫眼 | ✅ 已测试 |
| 小米智能门铃2 | ✅ 已测试 |

## 项目结构

```
├── nas/
│   ├── app.py                  # Flask 主服务
│   ├── Dockerfile              # Docker 构建文件
│   ├── requirements.txt        # Python 依赖
│   ├── sources.list            # apt 源配置
│   ├── .env.example            # 配置示例
│   └── face_relation.json.example # 人脸关系示例
├── models/
│   └── buffalo_l/              # InsightFace 人脸识别模型
├── pyscript/
│   └── video_doorbell.py       # HomeAssistant pyscript 脚本
├── .gitignore
└── README.md
```

## 准备

### 1. 配置文件

复制示例文件并填入你的实际配置：

```bash
cd nas
cp .env.example .env
cp face_relation.json.example face_relation.json
```

编辑 `.env` 配置项：

| 配置项 | 说明 |
|--------|------|
| `VIDEO_SAVE_DIR` | 视频保存路径 |
| `LLM_API_URL` | LMStudio本地大模型 API 地址（兼容 OpenAI 格式） |
| `LLM_MODEL` | 大模型名称 |
| `WECHAT_API_URL` | 微信推送 API 地址 |
| `WECHAT_GROUP_NAME` | 微信推送群名称 |
| `FACE_DB_PATH` | 人脸图片库路径（按人名分文件夹存放） |
| `INSIGHTFACE_ROOT` | InsightFace 模型根目录（buffalo_l 模型放在该目录下） |
| `INSIGHTFACE_MODEL` | InsightFace 模型名称，默认 `buffalo_l` |

编辑 `face_relation.json`，填写家人信息（用于 AI 分析时提供身份上下文）：

```json
{
    "张三": "张三的身份描述...",
    "李四": "李四的身份描述..."
}
```

### 2. 人脸库目录结构

在 `FACE_DB_PATH` 下按人名建立子文件夹，每人放入若干照片：

```
人脸/
├── 张三/
│   ├── 1.jpg
│   └── 2.jpg
├── 李四/
│   └── 1.jpg
└── 王二/
    └── 1.jpg
```

### 3. HomeAssistant

- 接入米家 `xiaomi_miot`
- HACS 安装 `pyscript`

### 4. InsightFace 模型

将 `buffalo_l` 模型文件放置在 `INSIGHTFACE_ROOT` 指定的目录下。

## 使用

### NAS / Docker 部署

把 `nas` 目录复制到你的 NAS 中，进入目录：

**Docker 环境：**

```bash
# 构建镜像
docker build -t midoorbell .

# 运行容器（挂载当前目录和视频存储目录）
docker run -it -p 5005:5005 \
  -v $(pwd):/app \
  -v /{你的api服务地址}:/nas \
  --device=/dev/dri:/dev/dri \
  midoorbell
```

**Linux 环境（不使用 Docker）：**

```bash
# 安装 ffmpeg 和硬件驱动
apt install ffmpeg

# 安装 Python 依赖
pip3 install -r requirements.txt

# 启动服务
nohup python3 app.py > midoorbell.log 2>&1 &
```

### 米家配置

把猫眼改为**实时查看模式**，否则 HA 中会显示猫眼离线，无法获取视频。

### HA 配置

1. 把 `pyscript/video_doorbell.py` 放入 HA 的 `pyscript` 配置目录
2. 修改脚本中的 `entity` 为你的猫眼实体 ID
3. 修改脚本中的 `nas_addr` 为你的 NAS 地址
4. YAML 配置重载 → **重载 Pyscript Python scripting**
5. 配置自动化：

```yaml
alias: 猫眼视频保存
description: ""
trigger:
  - platform: state
    entity_id:
      - camera.loock_v06_d9c1_video_doorbell  # 替换为你的猫眼实体ID
    attribute: motion_video_time
condition: []
action:
  - service: pyscript.video_doorbell
    data: {}
mode: single
```

## 处理流程

```
门铃触发 → HA 调用 pyscript → 请求 NAS /save_video
                                    ↓
                            下载 m3u8 并解密
                                    ↓
                            合并为 MP4 + 抽帧
                                    ↓
                            InsightFace 人脸识别
                                    ↓
                            大模型分析视频行为
                                    ↓
                            微信推送（视频 + 分析结果）
```

## 致谢

- 获取米家猫眼视频基于 [save_doorbell_video](https://github.com/wz1st/save_doorbell_video) 修改
- 微信消息推送功能参考 [wx4py](https://github.com/claw-codes/wx4py)

## 许可证

本项目采用 **AGPL-3.0** 许可证，附加商业使用限制。

- ✅ 个人学习、研究、非商业用途
- ❌ 未经授权的商业使用

