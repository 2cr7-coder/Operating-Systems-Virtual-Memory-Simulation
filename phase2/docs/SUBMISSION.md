# التسليم: إيه اللي في الملف وإزاي يترفع على GitHub

## ١. اللي في الأرشيف

```
main.py                 أوامر المشروع (parity / translate / sweep / compare / patterns / simulate)
vm/                     المحرك: العنوان، الـ page table، الـ TLB، الذاكرة، الخمس سياسات، الـ trace، الـ EMAT
vm/gui.py               الواجهة: سيرفر HTTP من الـ standard library فوق نفس المحرك
tools/make_charts.py    يرسم الرسوم اللي في العرض ويطبع الأرقام اللي وراها
charts/                 الرسوم الناتجة (levels.png / tlb.png / fault.png)
legacy/phase1/          نسخة كاملة من ملفات فيز ١ (المحرك والاختبارات وصفحة الويب) زي ما اترفعت
tests/                  166 اختبار
docs/DESIGN.md          التصميم والأرقام والحدود
docs/QA.md              إجابات الأسئلة المتوقعة في المناقشة
docs/shots/             صور الواجهة اللي في سلايد الـ GUI
العرض (CET212_Phase2_Presentation.pptx) بيتبعت لوحده مع الـZIP، ومش مرفوع على الريبو
requirements.txt        مفيش مكتبات مطلوبة للتشغيل، pytest للاختبارات، وmatplotlib للرسوم بس
```

## ٢. التشغيل

كل الأوامر دي بتتشغل من جوه فولدر المشروع (اللي هو `phase2/` في الريبو):

```
python3 main.py compare --accesses 500 --working-set 50 --frames 10 --seed 42
python3 main.py parity
python3 main.py translate --address 0x1A3C --levels 2 --level-bits 4+4
python3 main.py sweep --vary levels --values 1,2,3,4 --tlb-size 8
python3 main.py sweep --vary tlb-size --values 1,2,4,8,16,32 --levels 2
python3 main.py patterns --accesses 800 --working-set 60 --frames 10
python3 main.py simulate --tlb-size 8 --levels 2 --level-bits 4+4 --trace-steps 4
python3 main.py simulate --tlb-size 8 --levels 2 --level-bits 4+4 --emat
python3 tools/make_charts.py all
python3 main.py gui
python3 -m pytest
```

`python3 main.py gui` بيفتح الواجهة في المتصفح على `127.0.0.1:8000` (و`--port` لتغيير البورت، و`--no-browser` لو مش عايز يفتح المتصفح). الواجهة مش مكتبة زيادة: `http.server` من الـ standard library، فبتشتغل على أي جهاز فيه Python.

كل رقم في العرض بيتطلع من واحد من الأوامر دي. أوامر الرسوم بتطبع نفس الأرقام اللي بترسمها.

## ٣. الرفع على الريبو: فولدر جديد اسمه phase2

الطريقة دي **بتضيف** فيز ٢ في فولدر `phase2/` وبتسيب كل حاجة في الـ root زي ما هي: ملفات فيز ١، والـ README بتاعها، وأي ملف تاني. مفيش أي `git rm`، ومفيش نقل، ومفيش تعديل على ملف موجود.

الريبو: https://github.com/2cr7-coder/Operating-Systems-Virtual-Memory-Simulation

من جوه فولدر الريبو على جهازك:

```
# 1) اعمل فولدر جديد لفيز ٢
mkdir -p phase2

# 2) انسخ محتوى الأرشيف جواه
cp -r /path/to/CET212_Phase2_VirtualMemory/. phase2/

# 3) شوف اللي اتضاف (المفروض كله تحت phase2/ وبس)
git status

# 4) أضف الفولدر
git add phase2

# 5) ارفع
git commit -m "Phase 2: address translation, page table, TLB, five policies, EMAT, GUI, 166 tests"
git push
```

بعد الرفع، الأوامر بتتشتغل من جوه `phase2/`:

```
cd phase2
python3 main.py parity
```

**ملاحظة عن لينك العرض:** لينك الريبو اللي في سلايد ١ بيشاور على فولدر فيز ٢ على طول:
`https://github.com/2cr7-coder/Operating-Systems-Virtual-Memory-Simulation/tree/main/phase2`
عشان لو الدكتور فتحه أثناء المناقشة يلاقي كود فيز ٢، مش فيز ١ بس. لو الرفع ما تمش، رجّع اللينك للـ root.

**حاجات اختيارية مش مطلوبة للتسليم** (بعد المناقشة، مش قبلها):
- `__pycache__/` اللي كان مرفوع في الـ root بالغلط.
- ملفات مادة الويب اللي دخلت بالـ merge (`index.html`, `about.html`, `style.css`, `me.jpg`, `github-logo.png`): ليها نسخة في ريبو `web-assignment-1`.

## ٤. لو المشرف شغّل حاجة قدامك

كل أوامر `main.py` بتشتغل من غير أي إعداد، على Python 3.8 أو أحدث، من غير مكتبات.
الاختبارات محتاجة `pip install pytest`، والرسوم محتاجة `pip install matplotlib` (والأرقام بتتطبع من غيره).
