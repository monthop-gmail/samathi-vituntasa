# samathi-vituntasa

ระบบของหลักสูตรวิทันตสาสมาธิออนไลน์ ให้ผู้เรียนเรียนผ่าน [samathi101-clock](https://samathi101-clock.pages.dev/vituntasa)
พิธีกร AI พูดนำแต่ละขั้นของวัน คิวเดินต่อเอง เดินจงกรมและนั่งสมาธิใช้ตัวจับเวลาของ samathi101-clock

repo นี้เก็บเฉพาะระบบ (กฎการทำงาน เครื่องมือ) เนื้อหาหลักสูตรมีลิขสิทธิ์ของสถาบันพลังจิตตานุภาพ เก็บใน repo ส่วนตัวแยกต่างหาก ดู `CLAUDE.md`

```
python3 tools/mc_voice.py ../samathi101-clock/vituntasa/class.json --dry   # ดูบทพิธีกรที่จะส่งไปอ่าน
python3 tools/mc_voice.py ../samathi101-clock/vituntasa/class.json         # ทำเสียงพิธีกร (ต้องมี .env)
tools/content-git.sh status                                               # git ของ repo เนื้อหา
```

ต้องมี Python 3 และ ffmpeg
