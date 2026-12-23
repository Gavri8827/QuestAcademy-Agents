# דיאגרמת הצוות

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
 
כחול כהה: המנהל.

 תכלת: סוכנים שמציעים.
 
כתום: סוכנים שבודקים ורשאים לפסול.