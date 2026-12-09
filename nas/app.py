import sys, traceback
from flask import Flask, request
import urllib.parse, os, json, requests, m3u8, base64, cv2
import numpy as np
import insightface
from insightface.app import FaceAnalysis
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from datetime import datetime
import subprocess
from dotenv import load_dotenv

# 加载 .env 配置
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

app = Flask(__name__)

# ===================== 从环境变量读取配置 =====================
VIDEO_SAVE_DIR = os.getenv("VIDEO_SAVE_DIR") or "/app/videos"
LLM_API_URL = os.getenv("LLM_API_URL") or ""
LLM_MODEL = os.getenv("LLM_MODEL") or ""
WECHAT_API_URL = os.getenv("WECHAT_API_URL") or ""
WECHAT_GROUP_NAME = os.getenv("WECHAT_GROUP_NAME") or ""
# 视觉模型提示词（可放 .env 的 LLM_PROMPT 中覆盖，{people} 会被替换为识别到的人员）
LLM_PROMPT = os.getenv("LLM_PROMPT") or (
    "这是智能猫眼在门口拍摄的约6秒视频，画面中出现：{people}。"
    "请用一句话（50字内）客观描述视频内容，开头用【异常】、【亲情】或【日常】标注类别。"
    "重点关注两类内容：一、异常情况：陌生人在门口徘徊、东张西望、长时间停留、趴门窥探、试图开门等可疑行为，需明确指出并提醒注意；"
    "二、亲情点滴：家人外出或归来（如带宝宝出门、下班回家、买菜回来等），温馨如实描述。"
    "快递员、保洁、路人正常经过等场景如实简述即可。"
    "若画面是对面邻居家门口的活动，只如实记录其行为，绝对不要判定为异常或可疑。"
    "识别到家人时使用具体姓名。"
)
FACE_DB_PATH = os.getenv("FACE_DB_PATH") or "/app/face_db"
INSIGHTFACE_ROOT = os.getenv("INSIGHTFACE_ROOT") or "/root/.insightface"
INSIGHTFACE_MODEL = os.getenv("INSIGHTFACE_MODEL") or "buffalo_l"

# ===================== 人脸识别配置（从 JSON 文件加载） =====================
_face_relation_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "face_relation.json")
FACE_RELATION = {}
if os.path.exists(_face_relation_path):
    with open(_face_relation_path, "r", encoding="utf-8") as _f:
        FACE_RELATION = json.load(_f)
else:
    print(f"⚠️ 未找到 {_face_relation_path}，跳过人脸关系配置")
# ========================================================

# ===================== 初始化 InsightFace（本地模型，不下载） =====================
face_app = None
# InsightFace 会在 root 下自动拼接 models/ 子目录，所以 root 应该指向包含 models/buffalo_l 的父目录
_insightface_root = INSIGHTFACE_ROOT
_model_path = os.path.join(_insightface_root, "models", INSIGHTFACE_MODEL)
if not os.path.isdir(_model_path):
    # 兼容直接放在 root/buffalo_l 的情况
    _model_path = os.path.join(_insightface_root, INSIGHTFACE_MODEL)

if os.path.isdir(_model_path):
    face_app = FaceAnalysis(name=INSIGHTFACE_MODEL, root=_insightface_root, providers=["CPUExecutionProvider"])
    face_app.prepare(ctx_id=-1, det_size=(320, 320))
else:
    print(f"⚠️ 未找到 InsightFace 模型 ({_model_path})，跳过人脸识别初始化", flush=True)

# 加载家人人脸库
known_embeddings = []
known_names = []

def load_family_faces():
    global known_embeddings, known_names
    known_embeddings.clear()
    known_names.clear()

    if not face_app:
        print("⚠️ InsightFace 未初始化，跳过人脸库加载")
        return

    if not os.path.exists(FACE_DB_PATH):
        print(f"⚠️ 人脸库目录不存在: {FACE_DB_PATH}")
        return

    for person_name in os.listdir(FACE_DB_PATH):
        person_dir = os.path.join(FACE_DB_PATH, person_name)
        if not os.path.isdir(person_dir):
            continue
        for img_file in os.listdir(person_dir):
            if img_file.lower().endswith((".jpg", ".png", ".jpeg")):
                img = cv2.imread(os.path.join(person_dir, img_file))
                if img is None:
                    continue
                faces = face_app.get(img)
                if faces:
                    known_embeddings.append(faces[0].embedding)
                    known_names.append(person_name)
    print(f"✅ 已加载 {len(known_names)} 张人脸")

load_family_faces()

# ===================== 工具：识别人脸 =====================
def recognize_people_in_frame(img_path):
    try:
        if not face_app:
            return []
        img = cv2.imread(img_path)
        if img is None:
            return []
        faces = face_app.get(img)
        result = set()
        for face in faces:
            if not known_embeddings:
                continue
            # 余弦相似度匹配
            emb = face.embedding
            scores = [np.dot(emb, e) / (np.linalg.norm(emb) * np.linalg.norm(e)) for e in known_embeddings]
            best_idx = np.argmax(scores)
            if scores[best_idx] > 0.5:
                result.add(known_names[best_idx])
        return list(result)
    except:
        return []

# ===================== 原有代码完全不动 =====================
os.makedirs(VIDEO_SAVE_DIR, exist_ok=True)
os.makedirs(f"{VIDEO_SAVE_DIR}/tmp", exist_ok=True)

# 图片转 base64
def img_to_base64(img_path):
    with open(img_path, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode("utf-8")

@app.route('/save_video', methods=['POST'])
def save_video():
    try:
        current_date = datetime.now().strftime("%Y%m%d")
        data = request.form
        stream_url = urllib.parse.unquote(data['stream_address'])
        video_name = data['motion_video_time']

        day_dir    = f"{VIDEO_SAVE_DIR}/{current_date}"
        tmp_m3u8   = f"{VIDEO_SAVE_DIR}/tmp/{video_name}.m3u8"
        ts_dir     = f"{VIDEO_SAVE_DIR}/tmp/{video_name}"
        frame_dir  = f"{VIDEO_SAVE_DIR}/tmp/{video_name}_frames"
        out_mp4    = f"{day_dir}/{video_name}.mp4"
        cover_img  = f"{day_dir}/{video_name}.jpg"

        os.makedirs(day_dir, exist_ok=True)
        os.makedirs(ts_dir, exist_ok=True)
        os.makedirs(frame_dir, exist_ok=True)

        # 下载 m3u8
        res = requests.get(stream_url, timeout=10)
        with open(tmp_m3u8, "wb") as f:
            f.write(res.content)

        # 解密
        m3u8_obj = m3u8.loads(res.text)
        key = requests.get(m3u8_obj.keys[0].uri, timeout=10).content
        iv = bytes.fromhex(m3u8_obj.keys[0].iv.replace("0x", ""))
        cipher = AES.new(key, AES.MODE_CBC, iv)

        # 合成 ts 列表
        list_file = f"{ts_dir}/ts.list"
        with open(list_file, "w", encoding="utf-8") as f:
            for i, seg in enumerate(m3u8_obj.segments):
                ts_data = requests.get(seg.uri, timeout=15).content
                dec = unpad(cipher.decrypt(ts_data), AES.block_size)
                ts_path = f"{ts_dir}/{i}.ts"
                with open(ts_path, "wb") as f2:
                    f2.write(dec)
                f.write(f"file '{ts_path}'\n")

        # 转 MP4
        subprocess.run(f'''
        ffmpeg -y -f concat -safe 0 -i "{list_file}" -c:v libx264 -crf 23 -c:a aac "{out_mp4}"
        ''', shell=True)

        # ===================== 抽帧 =====================
        subprocess.run(f'ffmpeg -y -i "{out_mp4}" -vframes 1 "{cover_img}"', shell=True)
        subprocess.run(f'ffmpeg -y -i "{out_mp4}" -vf fps=2 -vsync vfr "{frame_dir}/%02d.jpg"', shell=True)

        # ===================== 🔥 识别人脸（新增） =====================
        detected_people = set()
        frame_files = sorted([f for f in os.listdir(frame_dir) if f.endswith(".jpg")])
        for fn in frame_files[:10]:
            people = recognize_people_in_frame(os.path.join(frame_dir, fn))
            detected_people.update(people)

        people_str = "、".join(detected_people) if detected_people else "陌生人"
        print("👤 识别到：", people_str)

        # ===================== 读取所有帧 =====================
        frames = sorted([os.path.join(frame_dir, f) for f in os.listdir(frame_dir) if f.endswith(".jpg")])

        # ===================== 🔥 把身份传给大模型（提示词来自环境变量 LLM_PROMPT） =====================
        prompt = LLM_PROMPT.replace("{people}", people_str)

        content = [{"type": "text", "text": prompt.strip()}]

        for img in frames:
            content.append({
                "type": "image_url",
                "image_url": {"url": img_to_base64(img)}
            })

        # ===================== AI 分析 =====================
        try:
            resp = requests.post(LLM_API_URL, json={
                "model": LLM_MODEL,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0.1
            }, timeout=180)
            ai_result = resp.json()["choices"][0]["message"]["content"]
        except Exception as e:
            ai_result = f"AI分析失败：{str(e)}"

        print("📹 视频全段AI分析：", ai_result)

        # ===================== 微信推送 =====================
        try:
            # 发视频
            file_url = f"{WECHAT_API_URL}/api/send/file?target_name={WECHAT_GROUP_NAME}&target_type=group"
            with open(out_mp4, "rb") as f:
                requests.post(file_url, files={"file": f}, timeout=60)

            # 发文字（带身份）
            requests.post(f"{WECHAT_API_URL}/api/send/text", json={
                "target_name": WECHAT_GROUP_NAME,
                "target_type": "group",
                "content": f"🏠 猫眼告警｜{people_str}\n{ai_result}"
            })
            print("✅ 微信推送成功")
        except Exception as e:
            print("❌ 微信推送失败：", e)

        # 清理
        subprocess.run(f"rm -rf {ts_dir} {frame_dir} {tmp_m3u8}", shell=True)

        return "OK"

    except Exception as e:
        return f"ERROR: {str(e)}"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5075, debug=False)