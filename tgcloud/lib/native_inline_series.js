import { escapeHtml, getIstParts } from './config.js';

// Morning episode data from app/services/daily_vichaar_library.py at python-ref 86e6aea.
const handcrafted = {
  "1": {
    "title": "Desk #14 Ka Kaala Register",
    "story": "Subah 5:15 baje jab Aarav library ke aakhiri kone wali Desk #14 par baitha, toh drawer mein ek purana kaala register mila. Pehle page par sirf itna likha tha: '113 din. 30 March tak bina ruke. Jo tik gaya, uski kahani palat jayegi.'",
    "quote": "Duniya tumhe pichhli haar se yaad rakhti hai, par tumhari asli pehchaan aaj ke pehle kadam se banti hai.",
    "twist": "Register ke aakhiri page (Page 113) par kisi ne Aarav ka poora naam pehle se likh rakha tha... par kisne?",
    "next_hint": "Kal Subah (Day 2): Page 2 par likha pehla ajeeb rule jo Aarav ka poora din palat dega."
  },
  "2": {
    "title": "Page 2 Ka Pehla Rule",
    "story": "Aarav ne subah uthte hi Page 2 khola — us par likha tha: 'Aaj 90 minute bina phone chhue sirf apna sabse weak topic padho, aur kisi ko mat batao.' Library mein Kabir ne use dekh kar taana maara ki ek saal baad bhi wahi purani desk par baitha hai.",
    "quote": "Jab log tumhari koshish par has rahe hon, samajh lo tum sahi raaste par chal pade ho.",
    "twist": "Aarav ne chupchaap timer chalaya — tabhi Meera ne uske desk par ek chhota paper slide kiya: 'Register kisi ko mat dikhana.'",
    "next_hint": "Kal Subah (Day 3): Meera ko us kaale register ke baare mein kaise pata tha?"
  },
  "3": {
    "title": "Meera Ki Chup Chetavni",
    "story": "Subah chai ke stall par Aarav ne Meera ko roka aur seedha poocha ki use Desk #14 ke register ka kaise pata. Meera bas halka sa muskurayi aur boli, 'Pichhle saal jo ladka wahan baithta tha, wo 30 March ke baad kabhi wapas nahi aaya — par uska result aaj bhi notice board par hai.'",
    "quote": "Shor machane wale bheed mein kho jaate hain; khamoshi se roz kaam karne wale itihaas likhte hain.",
    "twist": "Aarav notice board ke paas gaya toh topper photo ke neeche wahi handwriting thi jo register mein thi.",
    "next_hint": "Kal Subah (Day 4): Notice board par likhe roll number ke peeche chhupa ek naya raaz."
  },
  "4": {
    "title": "Bina Mood Ka Sabse Mushkil Ghanta",
    "story": "Aaj subah thand zyada thi aur Aarav ka bistar chhodne ka bilkul mann nahi tha. Usne register khola — Page 4 par sirf ek line thi: 'Aaj tumhara mann bahaana banayega; agar aaj jeet gaye toh agle 10 din aasaan ho jayenge.'",
    "quote": "Discipline wahi shuru hota hai jahan tumhara mood khatam ho jaata hai.",
    "twist": "Jaise hi Aarav ne apna pehla chapter khatam kiya, desk ke neeche tape se chipki ek chhoti chabi mili.",
    "next_hint": "Kal Subah (Day 5): Library ke purane locker #14 mein us chabi se kya khulne wala hai?"
  },
  "5": {
    "title": "Locker #14 Ka Adhoora Raaz",
    "story": "Subah library khulne se 10 minute pehle Aarav ne locker #14 khola. Andar koi paise ya kitaab nahi thi — sirf ek stopwatch aur ek purana mock test paper tha jisme us senior ke pehle test mein sirf 310 marks aaye the.",
    "quote": "Har topper ki kahani kamzor shuruwat se hi chalti hai; farq sirf itna hai ki wo beech mein ruka nahi.",
    "twist": "Mock paper ke peeche lal pen se ek warning likhi thi: 'Day 7 par Kabir se bhidna mat — bas apna score bolne dena.'",
    "next_hint": "Kal Subah (Day 6): Us senior ko Kabir ka naam 2 saal pehle kaise pata tha?"
  },
  "6": {
    "title": "Test Se Ek Din Pehle Ka Shor",
    "story": "Batch mein sab kal ke Sunday test ko lekar tension mein the aur Kabir sabke saamne Aarav ka mazaak uda raha tha. Aarav ne behes karne ke bajaye apni stopwatch on ki aur 3 ghante bina nazar uthaye revision poora kiya.",
    "quote": "Apni energy unhe samjhane mein mat kharch karo jo sirf tumhe girte hue dekhna chahte hain.",
    "twist": "Raat hone se pehle Aarav ne dekha ki uske bag se Page 7 wala sheet gayab hai.",
    "next_hint": "Kal Subah (Day 7): Pehla bada Sunday test — kya Aarav bina us sheet ke comeback karega?"
  },
  "7": {
    "title": "Day 7 · Pehla Asli Imtihaan",
    "story": "Subah 8 baje test hall mein baith kar Aarav ke haath thode kaamp rahe the, par usne register ke 6 din ke rules yaad kiye — pehle easy sawal, koi panic nahi. Jab result sheet lagi, toh Aarav ka score pichhli baar se 95 marks upar tha.",
    "quote": "Chhote-chhote 7 din ki imaandari bhi itna asar dikhati hai ki khud par bharosa laut aata hai.",
    "twist": "Result board ke paas Kabir chup khada tha — aur uske haath mein wahi phata hua Page 7 tha!",
    "next_hint": "Kal Subah (Day 8): Kabir ne Aarav ka Page 7 kyun chhupaya tha? Asli kahani ab shuru hogi."
  },
  "113": {
    "title": "Page 113 · 30 March",
    "story": "Aaj 30 March hai. 113 din pehle jo Aarav khud par shaq karta tha, aaj wahi subah 5 baje poore bharose ke saath Desk #14 par baitha hai. Usne aakhiri page khola — wahan likha tha: 'Tumne kisi ko nahi, apne dar ko haraya hai. Ab yeh register kisi aur ke liye chhod do.'",
    "quote": "113 din ki khamosh zid kisi bhi kismat ko badal sakti hai — bas aakhiri din tak maidan mat chhodna.",
    "twist": "Aarav ne muskurakar naye khali register ke pehle page par likha: 'Agla naam tumhara hai.' — Season 1 Complete!",
    "next_hint": "Kal se shuru hoga ek bilkul naya Safar — Season 2!"
  }
};

const seeds = [
  [
    "Subah Ki Khamosh Taiyaari",
    "Aarav ne aaj bina alarm snooze kiye apna 5 AM slot pakda aur register ka naya challenge khola. Class mein sab confuse the ki uski speed achanak itni tez kaise ho gayi.",
    "Kamyabi ek din ka shor nahi, roz subah ki chupchaap mehnat ka nateeja hoti hai.",
    "Test sheet ke kone mein kisi ne chupke se ek naya number likh diya tha..."
  ],
  [
    "Weak Topic Se Seedhi Takkar",
    "Register ke aaj ke page par likha tha ki jis chapter se sabse zyada dar lagta hai, subah wahi 45 minute pehle karna hai. Aarav ne bahaana chhoda aur seedha bhid gaya.",
    "Jis cheez se tum roz bhaagte ho, wahi tumhari sabse badi jeet ka darwaza hoti hai.",
    "Aarav ko usi chapter ke margin mein us senior ka shortcut formula mil gaya!"
  ],
  [
    "Kabir Ki Nayi Chaal",
    "Break time mein Kabir ne Aarav ke saamne fake difficulty ki afwah failayi taaki uska confidence hile. Meera ne ishaare se Aarav ko shaant rehne ko kaha.",
    "Shant dimaag har chalbaazi ko bina aawaz kiye hara deta hai.",
    "Shaam ko pata chala ki Kabir ka apna score is hafte gir gaya hai..."
  ],
  [
    "Bina Phone Ka 2-Hour Streak",
    "Aarav ne apna phone locker mein band kiya aur do ghante lagataar questions solve kiye. Pehli baar use laga ki distraction ke bina dimaag kitna tez chalta hai.",
    "Har baar jab tum distraction ko 'na' bolte ho, tum apne sapne ko 'haan' bolte ho.",
    "Locker kholte hi phone par ek missed call tha — wahi mysterious number!"
  ],
  [
    "Meera Ka Purana Raaz",
    "Library ki khidki ke paas baith kar Meera ne Aarav ko bataya ki Desk #14 par baithne wala senior bhi ek baar haar kar wapas aaya tha.",
    "Girna kismat ka hissa ho sakta hai, par wapas uthna tumhara faisla hota hai.",
    "Meera ne apna notebook khola — usme bhi usi register jaisa ek symbol bana tha!"
  ],
  [
    "Thakaan Par Discipline Ki Jeet",
    "Aaj Aarav ka sar bhaari tha aur mann keh raha tha aaj chhutti le lo. Par usne khud se kaha — sirf 30 minute aur, zero nahi hone dunga.",
    "Zero din mat aane do — thoda sa kaam bhi tumhari streak ko zinda rakhta hai.",
    "30 minute poore hote hi register ka ek chipka hua page khul gaya..."
  ],
  [
    "Galti Se Seekha Naya Rule",
    "Aaj ke practice set mein Aarav ke 6 sawal lagataar galat ho gaye. Pehle wo toot jaata tha, par aaj usne har galti ko lal pen se alag likh kar samjha.",
    "Galtiyan tumhe kamzor nahi banati — unhe chhupana tumhe kamzor banata hai.",
    "Un 6 galtiyon ka pattern dekh kar Aarav ko apni poori weakness samajh aa gayi!"
  ],
  [
    "Rank List Ka Jhatka",
    "Subah notice board par naya ranking list laga toh poore batch mein sannata chha gaya. Aarav pehli baar top 10 mein enter ho chuka tha.",
    "Mehnat jab sachchi ho toh taaliyan aur khamoshi dono tumhara swagat karti hain.",
    "List ke neeche kisi ne pencil se likha tha: 'Asli test abhi baaki hai.'"
  ],
  [
    "Pichhle Saal Ki Yaad",
    "Aaj Aarav ko wo din yaad aa gaya jab sabne uski qabiliyat par sawal uthaye the. Gusse ke bajaye usne us yaad ko apni subah ki energy bana liya.",
    "Logon ke taane dil par mat lo — unhe apni mehnat ka fuel bana lo.",
    "Tabhi coaching ke purane sir ne Aarav ko alag se apne cabin mein bulaya..."
  ],
  [
    "Senior Ka Naya Clue",
    "Register ke beech mein ek purana library card mila jis par ek hi line likhi thi: 'Aakhiri mahine mein speed nahi, shaanti jeetati hai.'",
    "Tez bhaagne wale aksar thak jaate hain; sahi pace wale manzil tak pahunchte hain.",
    "Library card ke peeche 30 March ka ek exact time likha tha!"
  ],
  [
    "Unexpected Dost Ka Saath",
    "Jab Aarav ek mushkil numerical mein atka tha, tab ek aise insaan ne uski madad ki jiski use bilkul umeed nahi thi. Ego chhod kar seekhne mein hi bhalai hai.",
    "Seekhne ke liye jhukna kabhi chhota nahi banata — wahi tumhe sabse aage le jaata hai.",
    "Madad karne wale ke haath mein wahi purana pen tha jo senior use karta tha..."
  ],
  [
    "Comeback Ki Nayi Raftaar",
    "Subah 6 baje thandi hawa ke beech Aarav ne apna purana timetable dekha aur muskuraya — jo kaam pehle namumkin lagta tha, ab uski aadat ban chuka tha.",
    "Bade sapne bade bhashan se nahi, roz ke chhote routine se poore hote hain.",
    "Register ke agle page par ek bada red star bana tha — kal kuch bada hone wala hai!"
  ]
];

const shortDay = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', weekday: 'short' });
const month = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', month: 'short' });
const firstDay = Date.parse('2026-12-08T00:00:00Z');
const clean = (value) => escapeHtml(String(value || '').replace(/[\u0900-\u097f]+/g, '')
  .replaceAll('**', '').replaceAll('__', '').replaceAll('\x60', '').replace(/[ \t]{2,}/g, ' ').trim()).replaceAll("'", '&#x27;');

export function inlineSeriesArticle(now = new Date()) {
  const { dayKey } = getIstParts(now);
  const elapsed = Math.max(0, (Date.parse(dayKey + 'T00:00:00Z') - firstDay) / 86400_000);
  const after = elapsed - 113;
  const season = after < 0 ? 1 : 2 + Math.floor(after / 100);
  const day = season === 1 ? elapsed + 1 : after % 100 + 1;
  const total = season === 1 ? 113 : 100;
  const finale = day === total;
  const tag = finale ? 'GRAND FINALE' : 'Ep ' + String(day).padStart(2, '0');
  let episode = season === 1 ? handcrafted[day] : null;
  if (!episode) {
    const [title, story, quote, twist] = seeds[(day - 1) % seeds.length];
    const nextTitle = seeds[day % seeds.length][0];
    episode = { title, story, quote, twist, next_hint: finale
      ? 'Season Finale complete — kal se naya chapter shuru hoga!'
      : 'Kal Subah (Day ' + (day + 1) + '): ' + nextTitle + ' — naya mod aane wala hai...' };
  }
  const date = shortDay.format(now) + ', ' + Number(dayKey.slice(-2)) + ' ' + month.format(now);
  const text = [
    '🌅 <b>SUBAH SERIES · UDAAN</b>',
    '<i>' + (season > 1 ? 'S' + season + ' · ' : '') + 'Day ' + day + ' / ' + total + ' · ' + date + ' · ' + tag + '</i>',
    '', '<b>' + tag + ': ' + clean(episode.title) + '</b>', '', clean(episode.story), '',
    '<blockquote>' + clean(episode.quote) + '</blockquote>', '',
    '⚡ <b>Twist:</b> <i>' + clean(episode.twist) + '</i>', '',
    '🔜 <i>' + clean(episode.next_hint) + '</i>', '', '— <i>Elisha</i> ✨',
  ].join('\n');
  return {
    type: 'article', id: 'series_' + day,
    title: "🎬 Today's Series · UDAAN (Day " + day + '/' + total + ')',
    description: episode.title,
    input_message_content: { message_text: text, parse_mode: 'HTML' },
  };
}
