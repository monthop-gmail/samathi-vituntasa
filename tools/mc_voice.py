#!/usr/bin/env python3
"""ทำเสียงพิธีกร AI ของห้องเรียนตามวัน (รูปแบบ samathi-class/1) ด้วย ElevenLabs

ใช้:  python3 tools/mc_voice.py <class.json> [--dry] [--force]
      ต้นแบบใน samathi101-clock:  python3 tools/mc_voice.py ../samathi101-clock/vituntasa/class.json

ทำอะไร
- อ่าน `intro` ของทุกขั้นตามลำดับคิวจริง (ขยาย `use` จาก `shared_steps` ขั้นที่ใช้ร่วมทำเสียงครั้งเดียว)
- ทำเสียงตาม `intro_voice` (monthop / salee) แปลงคำอ่านก่อนส่ง (ตาราง SAY ข้างล่าง) ข้อความบนจอไม่เปลี่ยน
- ปรับความดังทุกไฟล์เป็น −16 LUFS (เสียงสาลีจาก ElevenLabs เบากว่ามณฑปราว 5 dB)
- เขียนไฟล์ `mc/NN_<เสียง>.mp3` ข้างไฟล์คิว เลข NN เรียงตามลำดับคิว แล้วเขียน `intro_audio` กลับลงไฟล์คิว
- ใช้ไฟล์เดิมซ้ำเมื่อบทไม่เปลี่ยน ทำใหม่เฉพาะบทที่เพิ่มหรือแก้ (จับคู่จาก `mc/script.tsv` รอบก่อน
  ถ้าไม่มี script.tsv ใช้ไฟล์ใน `intro_audio` เดิมของขั้นนั้น) `--force` ทำใหม่ทั้งหมด
- `mc/script.tsv` บันทึก ไฟล์ / บทบนหน้า / บทที่ส่งไปอ่าน

อ่าน ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID (มณฑป), ELEVENLABS_VOICE_ID_FEMALE (สาลี) จาก .env ของ repo นี้
(ไม่ขึ้น git ห้ามพิมพ์ค่าออกมา) ต้องมี ffmpeg

แนวแบ่งเสียง (ผู้ประสานงานตัดสิน 17 ธ.ค. 2569): มณฑปเปิดและปิด สาลีพาช่วงกลาง — กำหนดใน `intro_voice` ของไฟล์คิว
เสียงพิธีกรพูดเฉพาะคำเชิญและประกาศ ไม่โคลนเสียงหลวงพ่อหรืออาจารย์ผู้บรรยาย
"""
import argparse, base64, copy, json, os, re, subprocess, sys, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICES = {"monthop": "ELEVENLABS_VOICE_ID", "salee": "ELEVENLABS_VOICE_ID_FEMALE"}
MODEL, SPEED, STABILITY = "eleven_v4", 0.9, 0.6
WORD = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]
PLACE = ["", "สิบ", "ร้อย", "พัน", "หมื่น", "แสน"]


def num_words(n):
    """จำนวนเต็มไม่เกินหลักแสน เป็นคำอ่านไทย (123 -> หนึ่งร้อยยี่สิบสาม)"""
    if n == 0:
        return WORD[0]
    s, out = str(n), []
    for i, ch in enumerate(s):
        d, p = int(ch), len(s) - i - 1
        if d == 0:
            continue
        if p == 1 and d == 1:
            out.append("สิบ")
        elif p == 1 and d == 2:
            out.append("ยี่สิบ")
        elif p == 0 and d == 1 and len(s) > 1:
            out.append("เอ็ด")
        else:
            out.append(WORD[d] + PLACE[p])
    return "".join(out)


def digit_word(ch):
    return WORD[int(ch)]


# ตารางคำอ่าน (เรียงตามลำดับที่ใช้) — ผู้ประสานงานฟังแล้วโอเค 17 ธ.ค. 2569
# รหัสหัวข้อแบบ samathi-kru (เล่ม.หมวด.ลำดับ) อ่านทีละส่วน: 2.1.01 -> "สอง จุด หนึ่ง จุด ศูนย์หนึ่ง"
SAY = [
    (r"(\d)\.(\d)\.(\d)(\d)", lambda m: f"{digit_word(m[1])} จุด {digit_word(m[2])} จุด {digit_word(m[3])}{digit_word(m[4])}"),
    (r"(\d)\.(\d)", lambda m: f"{digit_word(m[1])} จุด {digit_word(m[2])}"),
    (r"\d+", lambda m: num_words(int(m[0]))),
    ("วิทันตสาสมาธิ", "วิทันตะสาสมาธิ"),
]


def spoken(text):
    for pat, rep in SAY:
        text = re.sub(pat, rep, text)
    return re.sub(r"\s+", " ", text).strip()


def load_env():
    env = {}
    f = os.path.join(ROOT, ".env")
    if os.path.exists(f):
        for line in open(f, encoding="utf8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    env.update({k: v for k, v in os.environ.items() if k.startswith("ELEVENLABS_")})
    return env


def say(text, voice_id, key):
    body = {"text": text, "model_id": MODEL, "language_code": "th",
            "voice_settings": {"stability": STABILITY, "similarity_boost": 0.8, "speed": SPEED}}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
        data=json.dumps(body).encode(), method="POST",
        headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=180).read()
    except urllib.error.HTTPError as err:
        sys.exit(f"ElevenLabs ตอบ {err.code}: {err.read()[:300].decode('utf8', 'replace')}")


def loudnorm(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100",
                    "-c:a", "libmp3lame", "-b:a", "128k", dst], check=True)


def queue_steps(klass):
    """ขั้นที่มี intro ตามลำดับคิวจริง ไม่ซ้ำ (ขั้นใน shared_steps เป็น object เดียวกันทุกวัน)"""
    steps = []
    for day in klass["days"]:
        for st in day["steps"]:
            for s in (klass["shared_steps"][st["use"]] if "use" in st else [st]):
                if s.get("intro") and not any(s is x for x in steps):
                    steps.append(s)
    return steps


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("class_json")
    ap.add_argument("--dry", action="store_true", help="แสดงบทที่จะส่งไปอ่าน ไม่เรียก API ไม่เขียนไฟล์")
    ap.add_argument("--force", action="store_true", help="ทำเสียงใหม่ทุกขั้น")
    a = ap.parse_args()

    path = os.path.abspath(a.class_json)
    base = os.path.dirname(path)
    mc = os.path.join(base, "mc")
    klass = copy.deepcopy(json.load(open(path, encoding="utf-8")))
    steps = queue_steps(klass)

    old = {}  # intro -> mp3 bytes
    if not a.force:
        tsv = os.path.join(mc, "script.tsv")
        if os.path.exists(tsv):
            for line in open(tsv, encoding="utf-8").read().splitlines()[1:]:
                f, intro, _ = line.split("\t")
                if os.path.exists(os.path.join(mc, f)):
                    old[intro] = open(os.path.join(mc, f), "rb").read()
        for s in steps:
            f = s.get("intro_audio") and os.path.join(base, s["intro_audio"])
            if s["intro"] not in old and f and os.path.exists(f) and not os.path.exists(tsv):
                old[s["intro"]] = open(f, "rb").read()

    rows = [f"{i:02d}_{s['intro_voice']}.mp3\t{s['intro']}\t{spoken(s['intro'])}" for i, s in enumerate(steps, 1)]
    if a.dry:
        for r, s in zip(rows, steps):
            name, _, text = r.split("\t")
            print(("ใช้เดิม " if s["intro"] in old else "ทำใหม่ ") + name + "  " + text)
        return

    env = load_env()
    for v in {s["intro_voice"] for s in steps}:
        if v not in VOICES or not env.get(VOICES[v]):
            sys.exit(f"intro_voice '{v}': ต้องมี {VOICES.get(v, '?')} ใน .env")
    if not env.get("ELEVENLABS_API_KEY"):
        sys.exit("ต้องมี ELEVENLABS_API_KEY ใน .env")
    os.makedirs(mc, exist_ok=True)
    for r, s in zip(rows, steps):
        name, _, text = r.split("\t")
        out = os.path.join(mc, name)
        if s["intro"] in old:
            open(out, "wb").write(old[s["intro"]])
            print("ใช้เดิม", name)
        else:
            raw = out + ".raw.mp3"
            open(raw, "wb").write(say(text, env[VOICES[s["intro_voice"]]], env["ELEVENLABS_API_KEY"]))
            loudnorm(raw, out)
            os.remove(raw)
            print("ทำใหม่", name)
        s["intro_audio"] = "mc/" + name
    keep = {r.split("\t")[0] for r in rows}
    for f in os.listdir(mc):
        if re.match(r"\d\d_.*\.mp3$", f) and f not in keep:
            os.remove(os.path.join(mc, f))
    open(os.path.join(mc, "script.tsv"), "w", encoding="utf-8").write("ไฟล์\tบทบนหน้า\tบทที่ส่งไปอ่าน\n" + "\n".join(rows) + "\n")
    open(path, "w", encoding="utf-8").write(json.dumps(klass, ensure_ascii=False, indent=2) + "\n")
    print(len(steps), "ขั้น", {v: sum(1 for s in steps if s["intro_voice"] == v) for v in sorted({s["intro_voice"] for s in steps})})


if __name__ == "__main__":
    main()
