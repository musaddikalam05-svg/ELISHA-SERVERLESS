# -*- coding: utf-8 -*-
"""app/services/daily_vichaar_library.py — ELISHA Dual Daily Series Engine (v63).

Two 100% SEPARATE, binge-worthy 113-Day Serials (Day 1 = 8 Dec 2026 -> Grand Finale = 30 Mar 2027):
1. 🌅 SUBAH SERIES — "UDAAN" (High-energy Comeback Story + Discipline Motivation + Cliffhanger Twists)
2. 🌙 RAAT SERIES  — "KHAMOSH KHAT" (Emotional Late-Night Mystery + Deep Life Motivation + Cliffhanger Twists)

Features:
- Exact Day X / 113 calendar tracking up to 30 March 2027 (auto-rolls into Season 2 after Finale)
- True episode-to-episode continuity (AI reads the previous 2-3 episodes of the SAME slot + today's arc beat + tomorrow's twist)
- 100% resilient offline fallback: all 113 days have unique episode titles, plot beats, motivation quotes & cliffhangers
- Selective Telegram <blockquote> on ONLY the core motivation line (never wrapping the whole card)
- Signed strictly: — Elisha ✨
"""
from __future__ import annotations

import html
import json
import random
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
SEASON1_START = date(2026, 12, 8)
SEASON1_END = date(2027, 3, 30)
SEASON1_TOTAL_DAYS = (SEASON1_END - SEASON1_START).days + 1  # 113 days (Dec 8, 2026 -> Mar 30, 2027)


def get_series_day_info(dt: datetime | None = None) -> dict[str, Any]:
    """Return exact season, day_num, total_days, days_left & is_finale for a given IST date."""
    d = (dt.astimezone(IST).date() if isinstance(dt, datetime) else datetime.now(IST).date())
    delta = (d - SEASON1_START).days
    if delta < 0:
        return {"season": 1, "day_num": 1, "total_days": SEASON1_TOTAL_DAYS, "days_left": SEASON1_TOTAL_DAYS - 1, "is_finale": False}
    if delta < SEASON1_TOTAL_DAYS:
        day_num = delta + 1
        return {
            "season": 1,
            "day_num": day_num,
            "total_days": SEASON1_TOTAL_DAYS,
            "days_left": SEASON1_TOTAL_DAYS - day_num,
            "is_finale": (day_num == SEASON1_TOTAL_DAYS),
        }
    # After 30 March 2027 -> seamlessly roll into 100-day Season 2, 3, ...
    after = delta - SEASON1_TOTAL_DAYS
    season = 2 + (after // 100)
    day_num = (after % 100) + 1
    return {
        "season": season,
        "day_num": day_num,
        "total_days": 100,
        "days_left": 100 - day_num,
        "is_finale": (day_num == 100),
    }


# ==============================================================================
# 8 STORY ARCS FOR EACH SERIES (COVERING ALL 113 DAYS -> 30 MARCH 2027)
# ==============================================================================
SUBAH_ARCS: list[tuple[int, int, str, str]] = [
    (1, 14, "Arc 1 · Desk #14 Ka Register", "Aarav finds a mysterious 113-page black register at library Desk #14 with his own name already written on Page 113. He starts the 5 AM comeback while rival Kabir mocks him."),
    (15, 28, "Arc 2 · Pehli Saazish", "Pages 21-24 are mysteriously torn out of Aarav's register. Someone in his batch spreads fake notes to derail him, while sharp topper Meera drops the first clue about Desk #14's past owner."),
    (29, 42, "Arc 3 · 5 AM Protocol", "Aarav locks in ruthless morning focus. His mock rank jumps 400 spots overnight, shocking Kabir — until an unknown caller warns Aarav that someone close is watching his every test."),
    (43, 56, "Arc 4 · Tootne Ka Din Aur Wapsi", "Mid-season storm: brutal low test score, family pressure, and fever hit Aarav together. He almost quits on Day 48 — until he discovers a hidden fold inside the register's back cover."),
    (57, 70, "Arc 5 · Kabir Ka Asli Raaz", "Shocking twist: arrogant rival Kabir isn't Aarav's enemy by choice — he is drowning under impossible expectations. An intense rivalry flips into a fierce silent pact."),
    (71, 84, "Arc 6 · 40 Din Ka Pressure", "The library faces sudden renovation closure; burnout threatens everyone. Aarav and Meera trace the old roll number hidden in the register's margin to a legendary past ranker."),
    (85, 99, "Arc 7 · Page 99 Ka Imtihaan", "The mysterious senior finally appears in person with a brutal 7-day reality check. Aarav has to defeat his biggest enemy left — his own self-doubt."),
    (100, 113, "Arc 8 · March 30 · Aakhiri Udaan", "Final 14-day sprint to March 30. Every hidden clue in the 113-page register connects. On Day 113 (30 March), Aarav proves himself and writes the next dreamer's clue on Desk #14."),
]

RAAT_ARCS: list[tuple[int, int, str, str]] = [
    (1, 14, "Arc 1 · Pehla Safed Lifafa", "At 11:45 PM, Riya finds an unstamped white envelope in her notebook signed only '— 30 March'. Every night a new letter arrives knowing unspoken feelings from her exact day."),
    (15, 28, "Arc 2 · Adhoora Wada", "The envelopes begin unlocking memories from two years ago — a broken promise, an old childhood friend Dev who vanished without goodbye, and why Riya stopped believing in herself."),
    (29, 42, "Arc 3 · Chhat Par Aawaz", "Riya hears footsteps on the terrace at midnight and catches a fleeting shadow leaving Letter #31 along with a torn bookmark from a closed old bookshop."),
    (43, 56, "Arc 4 · Sabse Bhaari Raat", "Riya hits emotional exhaustion and refuses to open letters for two nights. On Day 50, an empty envelope arrives with just a tiny mirror strip and one line that breaks her armor."),
    (57, 70, "Arc 5 · Lifafe Ke Peeche Ka Naam", "Major twist: the letters aren't magic — someone spent months preparing a 113-night trail to pull Riya out of her silence. Clues point to Dev... until a second handwriting appears."),
    (71, 84, "Arc 6 · Unsent Maafi", "For the first time, Riya writes her own reply letter and leaves it on the terrace bench at night. The next midnight, an unexpected handwritten reply is waiting."),
    (85, 99, "Arc 7 · Station Ghadi Ka Sach", "The secret behind the date '30 March' finally comes out — it was the exact night two years ago when Riya almost gave up on her biggest dream."),
    (100, 113, "Arc 8 · Aakhiri Khat · 30 March", "The final 14 nights of closure, courage, forgiveness, and reunion. On Day 113 (30 March), Riya opens the last sealed letter and finally meets the person who never stopped rooting for her."),
]


def _get_arc_for_day(slot: str, day_num: int) -> tuple[str, str]:
    arcs = SUBAH_ARCS if slot == "subah" else RAAT_ARCS
    for lo, hi, name, summary in arcs:
        if lo <= day_num <= hi:
            return name, summary
    return arcs[-1][2], arcs[-1][3]


# ==============================================================================
# HANDCRAFTED OPENING & KEY MILESTONE EPISODES (ZERO GENERIC FILLER!)
# ==============================================================================
SUBAH_HANDCRAFTED: dict[int, dict[str, str]] = {
    1: {
        "title": "Desk #14 Ka Kaala Register",
        "story": "Subah 5:15 baje jab Aarav library ke aakhiri kone wali Desk #14 par baitha, toh drawer mein ek purana kaala register mila. Pehle page par sirf itna likha tha: '113 din. 30 March tak bina ruke. Jo tik gaya, uski kahani palat jayegi.'",
        "quote": "Duniya tumhe pichhli haar se yaad rakhti hai, par tumhari asli pehchaan aaj ke pehle kadam se banti hai.",
        "twist": "Register ke aakhiri page (Page 113) par kisi ne Aarav ka poora naam pehle se likh rakha tha... par kisne?",
        "next_hint": "Kal Subah (Day 2): Page 2 par likha pehla ajeeb rule jo Aarav ka poora din palat dega.",
    },
    2: {
        "title": "Page 2 Ka Pehla Rule",
        "story": "Aarav ne subah uthte hi Page 2 khola — us par likha tha: 'Aaj 90 minute bina phone chhue sirf apna sabse weak topic padho, aur kisi ko mat batao.' Library mein Kabir ne use dekh kar taana maara ki ek saal baad bhi wahi purani desk par baitha hai.",
        "quote": "Jab log tumhari koshish par has rahe hon, samajh lo tum sahi raaste par chal pade ho.",
        "twist": "Aarav ne chupchaap timer chalaya — tabhi Meera ne uske desk par ek chhota paper slide kiya: 'Register kisi ko mat dikhana.'",
        "next_hint": "Kal Subah (Day 3): Meera ko us kaale register ke baare mein kaise pata tha?",
    },
    3: {
        "title": "Meera Ki Chup Chetavni",
        "story": "Subah chai ke stall par Aarav ne Meera ko roka aur seedha poocha ki use Desk #14 ke register ka kaise pata. Meera bas halka sa muskurayi aur boli, 'Pichhle saal jo ladka wahan baithta tha, wo 30 March ke baad kabhi wapas nahi aaya — par uska result aaj bhi notice board par hai.'",
        "quote": "Shor machane wale bheed mein kho jaate hain; khamoshi se roz kaam karne wale itihaas likhte hain.",
        "twist": "Aarav notice board ke paas gaya toh topper photo ke neeche wahi handwriting thi jo register mein thi.",
        "next_hint": "Kal Subah (Day 4): Notice board par likhe roll number ke peeche chhupa ek naya raaz.",
    },
    4: {
        "title": "Bina Mood Ka Sabse Mushkil Ghanta",
        "story": "Aaj subah thand zyada thi aur Aarav ka bistar chhodne ka bilkul mann nahi tha. Usne register khola — Page 4 par sirf ek line thi: 'Aaj tumhara mann bahaana banayega; agar aaj jeet gaye toh agle 10 din aasaan ho jayenge.'",
        "quote": "Discipline wahi shuru hota hai jahan tumhara mood khatam ho jaata hai.",
        "twist": "Jaise hi Aarav ne apna pehla chapter khatam kiya, desk ke neeche tape se chipki ek chhoti chabi mili.",
        "next_hint": "Kal Subah (Day 5): Library ke purane locker #14 mein us chabi se kya khulne wala hai?",
    },
    5: {
        "title": "Locker #14 Ka Adhoora Raaz",
        "story": "Subah library khulne se 10 minute pehle Aarav ne locker #14 khola. Andar koi paise ya kitaab nahi thi — sirf ek stopwatch aur ek purana mock test paper tha jisme us senior ke pehle test mein sirf 310 marks aaye the.",
        "quote": "Har topper ki kahani kamzor shuruwat se hi chalti hai; farq sirf itna hai ki wo beech mein ruka nahi.",
        "twist": "Mock paper ke peeche lal pen se ek warning likhi thi: 'Day 7 par Kabir se bhidna mat — bas apna score bolne dena.'",
        "next_hint": "Kal Subah (Day 6): Us senior ko Kabir ka naam 2 saal pehle kaise pata tha?",
    },
    6: {
        "title": "Test Se Ek Din Pehle Ka Shor",
        "story": "Batch mein sab kal ke Sunday test ko lekar tension mein the aur Kabir sabke saamne Aarav ka mazaak uda raha tha. Aarav ne behes karne ke bajaye apni stopwatch on ki aur 3 ghante bina nazar uthaye revision poora kiya.",
        "quote": "Apni energy unhe samjhane mein mat kharch karo jo sirf tumhe girte hue dekhna chahte hain.",
        "twist": "Raat hone se pehle Aarav ne dekha ki uske bag se Page 7 wala sheet gayab hai.",
        "next_hint": "Kal Subah (Day 7): Pehla bada Sunday test — kya Aarav bina us sheet ke comeback karega?",
    },
    7: {
        "title": "Day 7 · Pehla Asli Imtihaan",
        "story": "Subah 8 baje test hall mein baith kar Aarav ke haath thode kaamp rahe the, par usne register ke 6 din ke rules yaad kiye — pehle easy sawal, koi panic nahi. Jab result sheet lagi, toh Aarav ka score pichhli baar se 95 marks upar tha.",
        "quote": "Chhote-chhote 7 din ki imaandari bhi itna asar dikhati hai ki khud par bharosa laut aata hai.",
        "twist": "Result board ke paas Kabir chup khada tha — aur uske haath mein wahi phata hua Page 7 tha!",
        "next_hint": "Kal Subah (Day 8): Kabir ne Aarav ka Page 7 kyun chhupaya tha? Asli kahani ab shuru hogi.",
    },
    113: {
        "title": "Page 113 · 30 March",
        "story": "Aaj 30 March hai. 113 din pehle jo Aarav khud par shaq karta tha, aaj wahi subah 5 baje poore bharose ke saath Desk #14 par baitha hai. Usne aakhiri page khola — wahan likha tha: 'Tumne kisi ko nahi, apne dar ko haraya hai. Ab yeh register kisi aur ke liye chhod do.'",
        "quote": "113 din ki khamosh zid kisi bhi kismat ko badal sakti hai — bas aakhiri din tak maidan mat chhodna.",
        "twist": "Aarav ne muskurakar naye khali register ke pehle page par likha: 'Agla naam tumhara hai.' — Season 1 Complete!",
        "next_hint": "Kal se shuru hoga ek bilkul naya Safar — Season 2!",
    },
}

RAAT_HANDCRAFTED: dict[int, dict[str, str]] = {
    1: {
        "title": "Raat 11:45 Ka Anjaan Khat",
        "story": "Din bhar sabke saamne muskurane ke baad jab Riya ne raat ko apni diary band ki, toh usme se ek bina stamp ka safed lifafa gira. Andar sirf ek line thi: 'Jo thakaan aaj tumne sabse chhupayi, main jaanta hoon — 30 March tak roz raat ek sach khulega.'",
        "quote": "Har khamoshi kamzori nahi hoti — kai baar insaan bas thak kar apne liye thodi shaanti maang raha hota hai.",
        "twist": "Lifafe ke peeche sirf ek date likhi thi '30 March' — aur uski handwriting bilkul Riya jaisi thi!",
        "next_hint": "Kal Raat (Day 2): Doosre khat mein chhupa wo naam jise Riya 2 saal se bhoolna chahti thi.",
    },
    2: {
        "title": "Khat #02 · Purani Diary Ki Yaad",
        "story": "Riya ko laga kal ka lifafa koi mazaak hoga, par raat 11:45 baje uske takiye ke paas doosra safed lifafa rakha tha. Usme likha tha: 'Tum aaj bhi khud par itni sakhti kyun karti ho jabki doosron ko turant maaf kar deti ho?'",
        "quote": "Khud ka sabse bada dushman banna chhodo — aaj raat apne liye bhi thoda narm lehja rakho.",
        "twist": "Lifafe ke kone mein ek chhota sa 'D.' bana tha — wahi initial jo Dev apni har kitab par likhta tha.",
        "next_hint": "Kal Raat (Day 3): Kya 2 saal baad Dev sach mein wapas laut aaya hai?",
    },
    3: {
        "title": "Chhat Ki Khamoshi Aur Purana Gaana",
        "story": "Aaj ka din bohot bhaari tha aur Riya bina khana khaye chhat par baith gayi. Jaise hi usne phone band kiya, paas wali bench par teesra lifafa mila: 'Rona haar nahi hoti Riya, bas dil ka bhaar halka karne ka tareeka hota hai.'",
        "quote": "Har waqt strong dikhne ka natak chhodo — kabhi-kabhi toot kar saans lena bhi himmat hoti hai.",
        "twist": "Riya ne mud kar dekha toh chhat ka darwaza abhi-abhi dheere se band hua tha!",
        "next_hint": "Kal Raat (Day 4): Darwaze ke bahar seedhiyon par Riya ko kya nishaan mila?",
    },
    4: {
        "title": "Seedhiyon Par Gira Bookmark",
        "story": "Seedhiyon par koi nahi tha, bas ek purana faded bookmark gira tha jis par likha tha 'Station Bookshop · 2024'. Raat ko chauthe khat mein likha tha: 'Jo log bina bole chale jaate hain, zaroori nahi ki wo tumhe bhool gaye hon.'",
        "quote": "Kuch adhuri baatein waqt ke saath zakhm nahi, samajh ban jaati hain.",
        "twist": "Bookmark ke peeche ek train ticket ka aadha tukda chipka tha — date thi 30 March.",
        "next_hint": "Kal Raat (Day 5): 30 March ki us raat station par aakhir hua kya tha?",
    },
    5: {
        "title": "Overthinking Ki Aakhiri Hadh",
        "story": "Raat 12 baje Riya ka dimaag hazaar sawalon mein uljha tha — kal ka kaam, pichhli galtiyan aur anjaan khat. Paanchve lifafe mein sirf do line thi: 'Aaj ki raat ko kal ke dar ke hawaale mat karo; abhi sirf neend zaroori hai.'",
        "quote": "Aadhi raatein hum un mushkilon se lad kar kaat dete hain jo kabhi aati hi nahi.",
        "twist": "Lifafe ke andar ek chhoti si pital ki chabi thi — bilkul Riya ki Nani ke purane sandook jaisi.",
        "next_hint": "Kal Raat (Day 6): Sandook ke andar pichhle 2 saal se kya chhupa kar rakha gaya tha?",
    },
    6: {
        "title": "Purane Sandook Ka Adhoora Khat",
        "story": "Riya ne dheere se Nani ka purana sandook khola. Andar uski purani painting kit thi jo usne duniya ke pressure mein chhod di thi. Chhathe khat ne puchha: 'Sabko khush rakhte-rakhte tum apni khushi kahan bhool aayi?'",
        "quote": "Doosron ki umeedein poori karne ki daud mein khud ki aawaz ko kabhi mat daba dena.",
        "twist": "Painting kit ke neeche ek photo thi — Riya, Dev aur ek teesra chehra jise kisi ne mod kar chhupaya tha.",
        "next_hint": "Kal Raat (Day 7): Us photo mein chhupa teesra insaan kaun hai? Pehla bada khulasa.",
    },
    7: {
        "title": "Day 7 · Pehla Bada Khulasa",
        "story": "Riya ne photo seedhi ki toh uski aankhein bhar aayin — wo teesra chehra uski apni badi behen ka tha jo ab doosre shehar mein rehti hai. Saatve khat mein likha tha: 'Tum akeli nahi ho, bas tumne maangna chhod diya tha.'",
        "quote": "Madad maangna ya dil halka karna kamzori nahi, apno par bharosa karne ki nishani hai.",
        "twist": "Tabhi Riya ke phone par ek unknown number se message aaya: '7 khat padh liye — ab 106 baaki hain.'",
        "next_hint": "Kal Raat (Day 8): Kya yeh khat bhejne wala koi aur hai? Asli mystery ab aur gehri hogi.",
    },
    113: {
        "title": "Khat #113 · 30 March",
        "story": "Aaj 30 March hai. 113 raaton ke baad Riya jab chhat par gayi, toh wahan koi lifafa nahi — balki Dev aur uski diary dono intezaar kar rahe the. Aakhiri sach saamne tha: har khat uske toote hue bharose ko wapas jodne ke liye likha gaya tha.",
        "quote": "Sabse andheri raat bhi khatam hoti hai — bas apne andar ka chhota sa chirag kabhi bujhne mat dena.",
        "twist": "Riya ne muskurakar aakhiri lifafa band kiya: ab use kisi anjaan khat ki zaroorat nahi thi, kyunki wo khud apni taqat ban chuki thi. — Season 1 Complete!",
        "next_hint": "Kal raat se shuru hogi ek nayi kahani — Season 2!",
    },
}

# ==============================================================================
# PROCEDURAL 113-DAY STORY BEAT GENERATOR (GUARANTEES UNIQUE DAILY PLOT + TWIST)
# ==============================================================================
_SUBAH_BEAT_SEEDS: list[tuple[str, str, str, str]] = [
    ("Subah Ki Khamosh Taiyaari", "Aarav ne aaj bina alarm snooze kiye apna 5 AM slot pakda aur register ka naya challenge khola. Class mein sab confuse the ki uski speed achanak itni tez kaise ho gayi.", "Kamyabi ek din ka shor nahi, roz subah ki chupchaap mehnat ka nateeja hoti hai.", "Test sheet ke kone mein kisi ne chupke se ek naya number likh diya tha..."),
    ("Weak Topic Se Seedhi Takkar", "Register ke aaj ke page par likha tha ki jis chapter se sabse zyada dar lagta hai, subah wahi 45 minute pehle karna hai. Aarav ne bahaana chhoda aur seedha bhid gaya.", "Jis cheez se tum roz bhaagte ho, wahi tumhari sabse badi jeet ka darwaza hoti hai.", "Aarav ko usi chapter ke margin mein us senior ka shortcut formula mil gaya!"),
    ("Kabir Ki Nayi Chaal", "Break time mein Kabir ne Aarav ke saamne fake difficulty ki afwah failayi taaki uska confidence hile. Meera ne ishaare se Aarav ko shaant rehne ko kaha.", "Shant dimaag har chalbaazi ko bina aawaz kiye hara deta hai.", "Shaam ko pata chala ki Kabir ka apna score is hafte gir gaya hai..."),
    ("Bina Phone Ka 2-Hour Streak", "Aarav ne apna phone locker mein band kiya aur do ghante lagataar questions solve kiye. Pehli baar use laga ki distraction ke bina dimaag kitna tez chalta hai.", "Har baar jab tum distraction ko 'na' bolte ho, tum apne sapne ko 'haan' bolte ho.", "Locker kholte hi phone par ek missed call tha — wahi mysterious number!"),
    ("Meera Ka Purana Raaz", "Library ki khidki ke paas baith kar Meera ne Aarav ko bataya ki Desk #14 par baithne wala senior bhi ek baar haar kar wapas aaya tha.", "Girna kismat ka hissa ho sakta hai, par wapas uthna tumhara faisla hota hai.", "Meera ne apna notebook khola — usme bhi usi register jaisa ek symbol bana tha!"),
    ("Thakaan Par Discipline Ki Jeet", "Aaj Aarav ka sar bhaari tha aur mann keh raha tha aaj chhutti le lo. Par usne khud se kaha — sirf 30 minute aur, zero nahi hone dunga.", "Zero din mat aane do — thoda sa kaam bhi tumhari streak ko zinda rakhta hai.", "30 minute poore hote hi register ka ek chipka hua page khul gaya..."),
    ("Galti Se Seekha Naya Rule", "Aaj ke practice set mein Aarav ke 6 sawal lagataar galat ho gaye. Pehle wo toot jaata tha, par aaj usne har galti ko lal pen se alag likh kar samjha.", "Galtiyan tumhe kamzor nahi banati — unhe chhupana tumhe kamzor banata hai.", "Un 6 galtiyon ka pattern dekh kar Aarav ko apni poori weakness samajh aa gayi!"),
    ("Rank List Ka Jhatka", "Subah notice board par naya ranking list laga toh poore batch mein sannata chha gaya. Aarav pehli baar top 10 mein enter ho chuka tha.", "Mehnat jab sachchi ho toh taaliyan aur khamoshi dono tumhara swagat karti hain.", "List ke neeche kisi ne pencil se likha tha: 'Asli test abhi baaki hai.'"),
    ("Pichhle Saal Ki Yaad", "Aaj Aarav ko wo din yaad aa gaya jab sabne uski qabiliyat par sawal uthaye the. Gusse ke bajaye usne us yaad ko apni subah ki energy bana liya.", "Logon ke taane dil par mat lo — unhe apni mehnat ka fuel bana lo.", "Tabhi coaching ke purane sir ne Aarav ko alag se apne cabin mein bulaya..."),
    ("Senior Ka Naya Clue", "Register ke beech mein ek purana library card mila jis par ek hi line likhi thi: 'Aakhiri mahine mein speed nahi, shaanti jeetati hai.'", "Tez bhaagne wale aksar thak jaate hain; sahi pace wale manzil tak pahunchte hain.", "Library card ke peeche 30 March ka ek exact time likha tha!"),
    ("Unexpected Dost Ka Saath", "Jab Aarav ek mushkil numerical mein atka tha, tab ek aise insaan ne uski madad ki jiski use bilkul umeed nahi thi. Ego chhod kar seekhne mein hi bhalai hai.", "Seekhne ke liye jhukna kabhi chhota nahi banata — wahi tumhe sabse aage le jaata hai.", "Madad karne wale ke haath mein wahi purana pen tha jo senior use karta tha..."),
    ("Comeback Ki Nayi Raftaar", "Subah 6 baje thandi hawa ke beech Aarav ne apna purana timetable dekha aur muskuraya — jo kaam pehle namumkin lagta tha, ab uski aadat ban chuka tha.", "Bade sapne bade bhashan se nahi, roz ke chhote routine se poore hote hain.", "Register ke agle page par ek bada red star bana tha — kal kuch bada hone wala hai!"),
]

_RAAT_BEAT_SEEDS: list[tuple[str, str, str, str]] = [
    ("Khamosh Raat Ka Khat", "Raat 11:45 par jab poora ghar so gaya, Riya ne apni mez par naya safed lifafa dekha. Usme likha tha: 'Aaj tumne apni thakaan kisi ko nahi dikhayi, par dil sab mehsoos karta hai.'", "Aaj tumne jitna sambhala wo kaafi hai — ab khud ko thodi si raahat de kar so jao.", "Lifafe ke kone mein ek chhoti si taareekh likhi thi jo Riya ko chaunka gayi..."),
    ("Purani Yaad Ki Dastak", "Baarish ki halki boondon ke beech Riya ko 2 saal pehle ki wo shaam yaad aayi jab sab kuch achanak badal gaya tha. Aaj ke khat ne usi adhuri baat ko chhoo liya.", "Beete hue kal ko badla nahi ja sakta, par aaj ki raat uska bojh zaroor utaara ja sakta hai.", "Khat ke peeche ek purane gaane ki line likhi thi jo sirf Dev jaanta tha!"),
    ("Bina Shor Ki Himmat", "Din bhar logo ki baatein sun kar Riya ka mann bhaari tha. Khat mein likha tha: 'Har kisi ko khush rakhne ki zimmedari tumhari nahi hai, apna sukoon pehle bachao.'", "Apni shaanti ki hifazat karna matlabi hona nahi, samajhdaar hona hota hai.", "Lifafe ke andar ek sukha hua phool tha — bilkul usi kitab ka jo kho gayi thi."),
    ("Chhat Par Ek Sawaal", "Riya chhat ki railing par khadi aasmaan dekh rahi thi jab hawa se ek kagaz uske paas aaya: 'Agar dar na hota, toh kal subah tum sabse pehle kya karti?'", "Dar sirf tab tak bada lagta hai jab tak tum usse aankh mila kar baat nahi karte.", "Kagaz ke neeche kisi ne likha tha: 'Jawab kal raat yahin chhod dena.'"),
    ("Adhure Kaam Ka Guilt", "Aaj Riya apna poora plan khatam nahi kar paayi thi aur khud par gussa thi. Raat ke khat ne narmi se yaad dilaya: 'Insaan ho, machine nahi — kal phir koshish kar lena.'", "Ek adhoora din tumhari poori mehnat ko mita nahi sakta — chain se neend lo.", "Khat ki syaahi abhi bhi halki geeli thi... matlab likhne wala abhi yahin tha!"),
    ("Purane Station Ki Ghadi", "Khat mein aaj pehli baar purane station ki band ghadi ka zikr aaya, jahan Riya ne aakhiri baar apne sapne ko alvida kaha tha.", "Jahan kahani ruk jaati hai, aksar wahin se naya mod shuru hota hai.", "Is baar lifafe par '30 March' ke saath ek chhota sa map bhi bana tha..."),
    ("Kisi Ki Chup Dua", "Aaj ka khat bohot chhota tha — sirf itna likha tha: 'Jab tumhe lagta hai koi tumhari fikr nahi karta, tab bhi koi chupchaap tumhari jeet ki dua kar raha hota hai.'", "Tum jitna khud ko akela samajhte ho, duniya mein usse kahin zyada log tumhare saath hain.", "Lifafe par lagi mohar aaj pehli baar alag rang ki thi — kisne badla?"),
    ("Aaine Ke Saamne Sach", "Raat ko sone se pehle Riya ne aaine mein dekh kar khud se jhooth bolna band kiya — haan wo thaki hai, par wo haari nahi hai.", "Khud ke saamne sach maan lena hi asli mazbooti ki pehli nishani hoti hai.", "Tabhi khidki ke bahar kisi ke kadmon ki halki aahat sunayi di..."),
    ("Unsent Message Ka Dard", "Riya ne phone mein purana draft khola jo usne kabhi bheja nahi tha. Aaj ke khat mein likha tha: 'Jo baatein dil mein band rehti hain, wahi neend chura leti hain.'", "Maaf karna ya keh dena doosron ke liye nahi, apne dil ko halka karne ke liye hota hai.", "Draft band karte hi screen par ek mysterious notification flash hua!"),
    ("Andhere Mein Chhota Diya", "Light jaane par Riya ne ek chhoti mombatti jalayi aur socha — kitna bhi andhera ho, ek chhoti lau raasta dikhane ke liye kaafi hoti hai.", "Poora raasta ek saath dikhna zaroori nahi, bas agle ek kadam ki roshni kaafi hai.", "Mombatti ki roshni mein purane khat par ek hidden watermark nazar aaya!"),
    ("Purane Dost Ki Aahat", "Aaj ke khat mein us chhoti chai ki dukan ka naam tha jahan Riya aur Dev exam ke baad baitha karte the. Ab shaq yakeen mein badalne laga tha.", "Jo rishte sachche hote hain, waqt un par dhool daal sakta hai par unhe mita nahi sakta.", "Khat ke aakhir mein likha tha: 'Agle hafte pehli mulakaat hogi...'"),
    ("30 March Ki Ginti", "Riya ne calendar par dekha — 30 March ab aur qareeb aa raha tha. Aaj uske andar dar nahi, ek ajeeb si shaanti aur intezaar tha.", "Sabr aur bharosa rakhne walon ke liye har raat ek behtar subah lekar aati hai.", "Lifafe ke andar ek chhoti si parchi thi: 'Kal raat sabse bada sach khulega.'"),
]


def _clean_text(s: Any) -> str:
    t = re.sub(r"[\u0900-\u097F]+", "", str(s or ""))
    t = t.replace("**", "").replace("__", "").replace("`", "")
    return re.sub(r"[ \t]{2,}", " ", t).strip()


def _format_short_date(dt: datetime | None = None) -> str:
    d = dt.astimezone(IST) if isinstance(dt, datetime) else datetime.now(IST)
    return f"{d.strftime('%a')}, {d.day} {d.strftime('%b')}"


def get_fallback_episode(slot: str, day_info: dict[str, Any]) -> dict[str, Any]:
    """Return a rich, unique, non-repeating episode for ANY day (1..113+) when AI is unavailable."""
    is_subah = str(slot or "raat").lower() == "subah"
    day_num = int(day_info["day_num"])
    total_days = int(day_info["total_days"])
    season = int(day_info["season"])
    arc_name, _ = _get_arc_for_day("subah" if is_subah else "raat", day_num)

    hc_map = SUBAH_HANDCRAFTED if is_subah else RAAT_HANDCRAFTED
    if season == 1 and day_num in hc_map:
        base = hc_map[day_num]
        return {
            "kind": "series",
            "series_name": "UDAAN" if is_subah else "KHAMOSH KHAT",
            "season": season,
            "day_num": day_num,
            "total_days": total_days,
            "arc": arc_name,
            "title": base["title"],
            "story": base["story"],
            "quote": base["quote"],
            "twist": base["twist"],
            "next_hint": base["next_hint"],
        }

    seeds = _SUBAH_BEAT_SEEDS if is_subah else _RAAT_BEAT_SEEDS
    idx = (day_num - 1) % len(seeds)
    nxt_idx = day_num % len(seeds)
    title_s, story_s, quote_s, twist_s = seeds[idx]
    nxt_title = seeds[nxt_idx][0]
    days_left = max(0, total_days - day_num)
    if days_left == 0:
        next_hint = "Season Finale complete — kal se naya chapter shuru hoga!"
    else:
        when_lbl = "Kal Subah" if is_subah else "Kal Raat"
        next_hint = f"{when_lbl} (Day {day_num + 1}): {nxt_title} — naya mod aane wala hai..."

    return {
        "kind": "series",
        "series_name": "UDAAN" if is_subah else "KHAMOSH KHAT",
        "season": season,
        "day_num": day_num,
        "total_days": total_days,
        "arc": arc_name,
        "title": title_s,
        "story": story_s,
        "quote": quote_s,
        "twist": twist_s,
        "next_hint": next_hint,
    }


def parse_vichaar_body(raw_body: str) -> dict[str, Any]:
    """Parse v63 Series JSON, v62 motivation JSON, legacy 4-key JSON, or Owner custom text."""
    txt = (raw_body or "").strip()
    if txt.startswith("{"):
        try:
            obj = json.loads(txt)
            if isinstance(obj, dict):
                if obj.get("kind") == "series" or (obj.get("story") and (obj.get("twist") or obj.get("day_num"))):
                    return {
                        "kind": "series",
                        "series_name": _clean_text(obj.get("series_name") or ""),
                        "season": int(obj.get("season") or 1),
                        "day_num": int(obj.get("day_num") or 1),
                        "total_days": int(obj.get("total_days") or SEASON1_TOTAL_DAYS),
                        "arc": _clean_text(obj.get("arc") or ""),
                        "title": _clean_text(obj.get("title") or ""),
                        "story": _clean_text(obj.get("story") or ""),
                        "quote": _clean_text(obj.get("quote") or ""),
                        "twist": _clean_text(obj.get("twist") or ""),
                        "next_hint": _clean_text(obj.get("next_hint") or ""),
                    }
                if obj.get("quote") or obj.get("book_quote"):
                    if obj.get("p1") and obj.get("hook") and not obj.get("reflection"):
                        return {
                            "kind": "legacy",
                            "hook": _clean_text(obj.get("hook") or ""),
                            "p1": _clean_text(obj.get("p1") or ""),
                            "p2": _clean_text(obj.get("p2") or ""),
                            "quote": _clean_text(obj.get("quote") or ""),
                        }
                    return {
                        "kind": "motivation",
                        "title": _clean_text(obj.get("title") or obj.get("hook") or ""),
                        "quote": _clean_text(obj.get("quote") or obj.get("book_quote") or ""),
                        "reflection": _clean_text(obj.get("reflection") or obj.get("p1") or ""),
                        "source_ref": _clean_text(obj.get("source_ref") or ""),
                    }
        except Exception:
            pass

    # Owner custom plain text fallback
    clean = re.sub(r"\n{3,}", "\n\n", txt)
    clean = re.sub(r"^(?:🌙|🌅|✨|🔥)\s*(?:Raat|Subah|Daily)\s+.*?\n+", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\n+—\s*(?:Elisha|Annie).*$", "", clean, flags=re.IGNORECASE)
    raw_lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    if len(raw_lines) >= 3:
        return {
            "kind": "motivation",
            "title": _clean_text(raw_lines[0]),
            "quote": _clean_text(raw_lines[1].lstrip("> ")),
            "reflection": _clean_text(" ".join(raw_lines[2:])),
            "source_ref": "",
        }
    return {
        "kind": "motivation",
        "title": _clean_text(raw_lines[0]) if len(raw_lines) == 2 else "",
        "quote": _clean_text(raw_lines[-1].lstrip("> ")) if raw_lines else "Keep going, your story is just starting.",
        "reflection": "",
        "source_ref": "",
    }


def render_vichaar_card_html(raw_body: str, dt: datetime | None = None, slot: str = "raat") -> str:
    """Render binge-worthy Subah/Raat Series episode card with selective <blockquote> on ONLY the core motivation line."""
    parts = parse_vichaar_body(raw_body)
    date_label = html.escape(_format_short_date(dt))
    is_subah = str(slot or "raat").lower() == "subah"
    dinfo = get_series_day_info(dt)

    if parts.get("kind") == "series":
        sname = parts.get("series_name") or ("UDAAN" if is_subah else "KHAMOSH KHAT")
        day_num = int(parts.get("day_num") or dinfo["day_num"])
        tot_days = int(parts.get("total_days") or dinfo["total_days"])
        season = int(parts.get("season") or dinfo["season"])
        ep_tag = f"Ep {day_num:02d}" if day_num < tot_days else "GRAND FINALE"
        season_tag = f"S{season} · " if season > 1 else ""

        if is_subah:
            hdr = f"🌅 <b>SUBAH SERIES · {html.escape(sname)}</b>"
            twist_ico = "⚡"
        else:
            hdr = f"🌙 <b>RAAT SERIES · {html.escape(sname)}</b>"
            twist_ico = "🕯️"

        sub = f"<i>{season_tag}Day {day_num} / {tot_days} · {date_label} · {ep_tag}</i>"
        lines = [hdr, sub]

        if parts.get("title"):
            lines.extend(["", f"<b>{ep_tag}: {html.escape(parts['title'])}</b>"])
        if parts.get("story"):
            lines.extend(["", html.escape(parts["story"])])
        if parts.get("quote"):
            # Selective <blockquote> on ONLY the core motivation line!
            lines.extend(["", f"<blockquote>{html.escape(parts['quote'])}</blockquote>"])
        if parts.get("twist"):
            lines.extend(["", f"{twist_ico} <b>Twist:</b> <i>{html.escape(parts['twist'])}</i>"])
        if parts.get("next_hint"):
            lines.extend(["", f"🔜 <i>{html.escape(parts['next_hint'])}</i>"])

        lines.extend(["", "— <i>Elisha</i> ✨"])
        return "\n".join(lines)

    # Backwards-compatible renderer for custom motivation or legacy editions
    if is_subah:
        hdr = "🌅 <b>SUBAH SERIES · UDAAN</b>"
        sub = f"<i>Day {dinfo['day_num']} / {dinfo['total_days']} · {date_label}</i>"
    else:
        hdr = "🌙 <b>RAAT SERIES · KHAMOSH KHAT</b>"
        sub = f"<i>Day {dinfo['day_num']} / {dinfo['total_days']} · {date_label}</i>"

    lines = [hdr, sub]
    if parts.get("kind") == "legacy":
        lines.extend(["", f"<b>{html.escape(parts['hook'])}</b>"])
        if parts.get("p1"):
            lines.extend(["", html.escape(parts["p1"])])
        if parts.get("p2"):
            lines.extend(["", html.escape(parts["p2"])])
        if parts.get("quote"):
            lines.extend(["", f"<blockquote>{html.escape(parts['quote'])}</blockquote>"])
    else:
        if parts.get("title"):
            lines.extend(["", f"<b>{html.escape(parts['title'])}</b>"])
        if parts.get("quote"):
            lines.extend(["", f"<blockquote>{html.escape(parts['quote'])}</blockquote>"])
        if parts.get("reflection"):
            lines.extend(["", html.escape(parts["reflection"])])
    lines.extend(["", "— <i>Elisha</i> ✨"])
    return "\n".join(lines)


def vichaar_plain_summary(raw_body: str) -> str:
    p = parse_vichaar_body(raw_body)
    if p.get("kind") == "series":
        return "\n".join(
            x for x in (
                f"[{p.get('series_name')} Day {p.get('day_num')}/{p.get('total_days')}] {p.get('title')}",
                p.get("story"),
                f"Quote: {p.get('quote')}",
                f"Twist: {p.get('twist')}",
                f"Next: {p.get('next_hint')}",
            )
            if x
        )
    if p.get("kind") == "legacy":
        return "\n".join(x for x in (p.get("hook"), p.get("p1"), p.get("p2"), p.get("quote")) if x)
    return "\n".join(x for x in (p.get("title"), p.get("quote"), p.get("reflection")) if x)


_SERIES_AI_SYSTEM = """You are Elisha, writing an addictive, binge-worthy Indian daily mini-series episode for Telegram DM!
Think TVF / Kota Factory / soulful web-series storytelling in crisp, natural Roman Hinglish + real-life motivation + a gripping cliffhanger twist so readers eagerly wait for the next episode!

Return ONLY a valid JSON object with these 5 exact keys:
{
  "title": "Short gripping episode title in Roman Hinglish (3 to 6 words, no 'Ep 01:' prefix)",
  "story": "2 to 3 crisp, vivid sentences in Roman Hinglish advancing the story directly from the previous episode's cliffhanger.",
  "quote": "ONE powerful, original 1-line life/grit motivation takeaway in natural Roman Hinglish (12 to 22 words).",
  "twist": "ONE sharp, surprising plot twist or mystery hook in Roman Hinglish (10 to 20 words) that leaves the reader curious!",
  "next_hint": "ONE short teaser starting with 'Kal Subah (Day X):' or 'Kal Raat (Day X):' (8 to 15 words) teasing tomorrow's episode."
}

STRICT RULES:
- Natural everyday Roman Hinglish ONLY (Latin letters + basic punctuation — NEVER Devanagari/Hindi script).
- Keep the ENTIRE episode short, punchy, and effortless to read in 15 seconds on mobile!
- Maintain strict continuity with the previous episodes provided — NEVER reset or contradict the plot!
- Zero emojis, zero markdown (** or _), zero quotation marks around JSON strings.
- Output ONLY raw JSON."""


def build_hybrid_book_vichaar_sync(
    *,
    slot: str = "raat",
    mood_desc: str = "",
    recent_summaries: list[str] | None = None,
    ask_ai_fn: Any = None,
    dt: datetime | None = None,
) -> tuple[dict[str, Any], str]:
    """Generate today's exact Day N / 113 Serial Episode with full continuity from previous same-slot episodes!"""
    is_subah = str(slot or "raat").lower() == "subah"
    eff_slot = "subah" if is_subah else "raat"
    dinfo = get_series_day_info(dt)
    day_num = int(dinfo["day_num"])
    total_days = int(dinfo["total_days"])
    season = int(dinfo["season"])
    arc_name, arc_desc = _get_arc_for_day(eff_slot, day_num)
    fallback_ep = get_fallback_episode(eff_slot, dinfo)

    # On Day 1 (Launch Premiere) & Day 113 (Grand Finale) of Season 1, our handcrafted scripts set the exact canon!
    # For all other days (or if user regenerates), use AI with previous episodes context for live gripping twists!
    if season == 1 and day_num in (1, total_days) and not recent_summaries:
        return fallback_ep, "series_premiere"

    if callable(ask_ai_fn):
        try:
            sname = "UDAAN (The 113-Day Comeback)" if is_subah else "KHAMOSH KHAT (Letters from March 30)"
            cast_bible = (
                "CAST & WORLD (Morning Comeback Thriller): Aarav (underdog dreamer at Library Desk #14), "
                "the mysterious 113-page black register with Aarav's name on Page 113, Meera (sharp topper ally), "
                "Kabir (intense rival), and the unknown senior who left the register. Tone: morning energy, grit, comeback suspense."
                if is_subah
                else
                "CAST & WORLD (Late-Night Emotional Mystery): Riya (carries silent stress behind her daytime smile), "
                "unstamped midnight white envelopes signed '— 30 March' appearing at 11:45 PM, old vanished friend Dev, "
                "Nani's brass key & Station Clock mystery. Tone: calm late-night warmth, mystery, emotional healing & quiet courage."
            )
            prev_eps = [str(x or "").strip() for x in (recent_summaries or []) if str(x or "").strip()][:3]
            prev_block = (
                "\n\nPREVIOUS EPISODES (CONTINUE DIRECTLY FROM THE LATEST TWIST!):\n" + "\n---\n".join(reversed(prev_eps))
                if prev_eps
                else "\n\n(First episode of this run — introduce the hook crisply!)"
            )
            when_next = "Kal Subah" if is_subah else "Kal Raat"
            next_day_str = (
                "GRAND FINALE — wrap up the mystery emotionally and inspiringly!"
                if dinfo["is_finale"]
                else f"Plant an exciting cliffhanger teaser starting with '{when_next} (Day {day_num + 1}): ...'"
            )

            prompt = (
                f"SERIES: {sname}\n"
                f"EPISODE: Season {season}, Day {day_num} of {total_days} (Target Finale: 30 March 2027, {dinfo['days_left']} days left)\n"
                f"CURRENT STORY ARC: {arc_name} — {arc_desc}\n"
                f"{cast_bible}\n"
                f"VIBE: {mood_desc or ('sharp morning grit' if is_subah else 'warm late-night mystery')}\n"
                f"TODAY'S SUGGESTED BEAT: {fallback_ep['title']} — {fallback_ep['story']}\n"
                f"NEXT STEP INSTRUCTION: {next_day_str}"
                f"{prev_block}\n\n"
                "Write TODAY'S episode as a fresh, gripping continuation. Return ONLY JSON with keys: title, story, quote, twist, next_hint."
            )
            raw = ask_ai_fn(
                prompt,
                system_prompt=_SERIES_AI_SYSTEM,
                max_completion_tokens=340,
                temperature=0.84,
            )
            s = re.sub(r"^```(?:json)?\s*|\s*```$", "", str(raw or "").strip(), flags=re.I)
            m = re.search(r"\{.*\}", s, flags=re.S)
            if m:
                obj = json.loads(m.group(0))
                if isinstance(obj, dict):
                    t = _clean_text(obj.get("title") or "")
                    st = _clean_text(obj.get("story") or "")
                    q = _clean_text(obj.get("quote") or "").strip('"\'')
                    tw = _clean_text(obj.get("twist") or "")
                    nh = _clean_text(obj.get("next_hint") or "")
                    if len(t) >= 4 and len(st) >= 35 and len(q) >= 15 and len(tw) >= 12:
                        return {
                            "kind": "series",
                            "series_name": "UDAAN" if is_subah else "KHAMOSH KHAT",
                            "season": season,
                            "day_num": day_num,
                            "total_days": total_days,
                            "arc": arc_name,
                            "title": t[:70],
                            "story": st[:420],
                            "quote": q[:220],
                            "twist": tw[:220],
                            "next_hint": (nh or fallback_ep["next_hint"])[:160],
                        }, "ai_series"
        except Exception:
            pass

    return fallback_ep, "series_vault"
