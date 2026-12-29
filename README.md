<div dir="rtl">

# &rlm;✈️ The Trip Quest

### טיול קבוצתי שמתכנן צוות סוכני AI

## 🎯 מה עשיתי בפרויקט

בניתי צוות של חמישה סוכני AI שמתכנן טיול קבוצתי ל-5 מטיילים.<br>
הצוות מקבל תרחיש עם תאריכים, תקציב, ומגבלות ורצונות של כל מטייל, ומחזיר תוכנית מלאה: תחבורה, לינה, מסלול יומי ותקציב.<br>
אם אי אפשר לעמוד בכל האילוצים, הוא עוצר, מסביר למה ושואל את נועה, מארגנת הטיול, איזו חלופה היא מעדיפה.

עבדתי בארבעה שלבים:

1. **[סוכן יחיד](your_solution/stage1-single-agent/):** נתתי לסוכן אחד לתכנן הכול, ותיעדתי איפה הוא נכשל.
2. **[תכנון הצוות](your_solution/stage2-team-design/):** חילקתי את העבודה לסוכנים לפי הכשלים שמצאתי.
3. **[בניית הסוכנים](your_solution/stage3-agents/):** בניתי כל סוכן ובדקתי אותו לבד.
4. **[חיבור הצוות](your_solution/stage4-travel-agent/):** סוכן הנסיעות מנהל את כולם, והצוות רץ אוטומטית על ארבעת התרחישים.

---

## 🛠️ טכנולוגיות

- &rlm;**Python:** הקוד של הסוכנים ושל החיבור ביניהם.
- &rlm;**OpenAI API, מודל `gpt-6-luna`:** כל סוכן הוא פרומפט משלו, ומחזיר תשובה במבנה JSON.
- &rlm;**python-dotenv:** טעינת מפתח ה-API ושם המודל מקובץ <code dir="ltr">.env</code> מקומי.
- &rlm;**pytest:** בדיקות אוטומטיות לסוכנים ולצוות.

---

## 👥 הצוות

<table dir="rtl">
  <tr>
    <td align="right" width="220"><b>סוכן</b></td>
    <td align="right" width="640"><b>מה הוא עושה</b></td>
  </tr>
  <tr>
    <td align="right"><b>סוכן הנסיעות</b> (המנהל)</td>
    <td align="right">בוחר יעד, מעביר את כל ההודעות, ומחליט מתי התוכנית מאושרת ומתי פונים לנועה</td>
  </tr>
  <tr>
    <td align="right"><b>חוקים</b></td>
    <td align="right">בודק דרכון, מסמכים, חובת חו"ל, שבת, זמנים וחפיפות</td>
  </tr>
  <tr>
    <td align="right"><b>תקציב</b></td>
    <td align="right">בודק את תקציב הקבוצה ואת התקרה האישית. הסכומים מחושבים בקוד</td>
  </tr>
  <tr>
    <td align="right"><b>תחבורה</b></td>
    <td align="right">מציע הלוך וחזור לכל מטייל</td>
  </tr>
  <tr>
    <td align="right"><b>תוכנית טיול</b></td>
    <td align="right">בוחר מלון ופעילויות ובונה את הימים</td>
  </tr>
</table>

### דיאגרמת הצוות

```mermaid
flowchart TD
    TA["סוכן הנסיעות (המנהל)"]
    TA <-->|"יעד / לוז תחבורה"| T["סוכן תחבורה"]
    TA <-->|"לוז תחבורה / תוכנית טיול"| P["סוכן תוכנית טיול"]
    TA <-->|"הצעה / אישור או וטו"| R["סוכן חוקים"]
    TA <-->|"הצעה / אישור או וטו"| B["סוכן תקציב"]
 
    classDef manager fill:#252C52,color:#ffffff,stroke:#252C52
    classDef propose fill:#D6E4FF,color:#111111,stroke:#4A6FB5
    classDef check fill:#FFE3C2,color:#111111,stroke:#C77A1E
    class TA manager
    class T,P propose
    class R,B check
```

הסוכנים לא מדברים זה עם זה: כל הודעה עוברת דרך סוכן הנסיעות. בתכלת הסוכנים שמציעים, ובכתום הסוכנים שבודקים ורשאים לפסול. הצעה שנפסלה חוזרת לתיקון, עד 3 סבבים.

---

## 🧪 תהליך Testing

1. **כל סוכן לבד:** 33 מקרים עם המודל האמיתי, למשל טיסה בשבת או חריגה מהתקציב.
2. **החיבור בין הסוכנים, בלי מודל:** סוכנים מדומים בודקים אישור, פסילה ותיקון, עצירה אחרי 3 סבבים ותשובה שבורה.
3. **הצוות המלא:** כל תרחיש רץ 3 פעמים לפחות עם המודל האמיתי. הרצה עוברת רק אם `validate.py` עבר וההחלטה נכונה. הוספתי גם מקרה שבו חייבים לפנות לנועה: תרחיש 2 עם דרישה לחו"ל.
4. **התשובה של נועה:** בדיקה שהמערכת מבינה תשובה חופשית ובוחרת את החלופה המתאימה.
5. **מעקב ותיקון:** כל צעד נשמר, ודוח HTML מראה באיזה צעד הייתה טעות ואיזה סוכן גרם לה. לפי הדוח תיקנתי והרצתי שוב.

---

## 📁 מבנה הקוד

</div>

```text
yourProjectCode/
├── agents/    # חמשת הסוכנים, קובץ לכל סוכן
│   ├── travel_agent.py
│   ├── rules.py
│   ├── budget.py
│   ├── transport.py
│   └── trip_planner.py
├── trip_team/ # החיבור בין הסוכנים
│   ├── run_team.py
│   ├── ask_noa.py
│   ├── agent_skeleton.py
│   └── travel_data.py
├── testing/   # הבדיקות
│   ├── single_agents/
│   ├── full_team/
│   ├── run_viewer/
│   ├── drafts/
│   ├── outputs_s0/
│   └── reports/
├── live_chat/ # צ'אט חי עם הצוות
├── plans/     # תוכניות העבודה לקוד ולבדיקות
├── single_agent.py
├── .env.example
└── README.md
```

<div dir="rtl">

---

## 🚀 איך מריצים

1. **מורידים את הפרויקט** ונכנסים לתיקיית הקוד:
   ```bash
   git clone https://github.com/Gavri8827/QuestAcademy-Agents.git
   cd QuestAcademy-Agents/your_solution/yourProjectCode
   ```
2. **יוצרים סביבה וירטואלית ומפעילים אותה**:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```
   (ב-Mac/Linux: <code dir="ltr">python3 -m venv venv</code> ואז <code dir="ltr">source venv/bin/activate</code>)
3. **מתקינים את הספריות**:
   ```bash
   pip install openai python-dotenv
   ```
4. **מגדירים את המפתח:** מעתיקים את <code dir="ltr">.env.example</code> לקובץ בשם <code dir="ltr">.env</code> באותה תיקייה, וכותבים בו את `OPENAI_API_KEY`. שם המודל כבר מופיע שם.
5. **מריצים את הצוות** על ארבעת התרחישים:
   ```bash
   python trip_team/run_team.py
   ```
   התוצרים נשמרים ב-<code dir="ltr">your_solution/outputs/</code> ומחליפים קבצים קיימים.

</div>
