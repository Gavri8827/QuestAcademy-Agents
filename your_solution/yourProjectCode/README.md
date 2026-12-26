<div dir="rtl">

# ✈️ צוות סוכני הנסיעות: קוד הפרויקט

> **חמישה סוכנים ב-Python עם OpenAI:** סוכן נסיעות שמנהל את הצוות, חוקים, תקציב, תחבורה ומתכנן טיול.
>
> הסוכנים נמצאים ב-`agents/`, וההרצה ב-`trip_team/`.

---

## 🚀 איך מריצים

1. בתוך `your_solution/yourProjectCode` **יוצרים סביבה**:

   ```bash
   python -m venv venv
   ```

   **ומפעילים אותה**:

   ```bash
   venv\Scripts\activate
   ```

   (ב-Mac/Linux: `source venv/bin/activate`)

2. **מתקינים את הספריות**:

   ```bash
   pip install openai python-dotenv
   ```

3. **מעתיקים את `.env.example`** לקובץ בשם `.env` באותה תיקייה, וכותבים בו את `OPENAI_API_KEY`.

4. **מריצים את ארבעת התרחישים**:

   ```bash
   python trip_team/run_team.py
   ```

   (או רק חלק מהם: `python trip_team/run_team.py s1 s2`)

   התוצרים נשמרים ב-`your_solution/outputs/` ומחליפים קבצים קיימים.

5. **בודקים את התוצרים**:

   ```bash
   python ../../instructions_and_data/selfValidationTool/validate.py
   ```

</div>