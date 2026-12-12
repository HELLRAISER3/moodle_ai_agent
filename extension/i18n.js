// UI texts are looked up by their English wording; anything missing falls back to English.
const UK = {
  // onboarding
  "Create account": "Створити акаунт",
  "I already have an account": "Я вже маю акаунт",
  "Connecting…": "Підключення…",
  "Copilot that lives in your university site": "Копілот, що живе на сайті твого університету",
  "Email": "Електронна пошта",
  "Password": "Пароль",
  "Choose a password (8+ characters)": "Придумай пароль (від 8 символів)",
  "Moodle address": "Адреса Moodle",
  "Moodle login": "Логін Moodle",
  "Moodle password": "Пароль Moodle",
  "Invite code": "Код запрошення",
  "Invite code (if you were given one)": "Код запрошення (якщо тобі його дали)",
  "Create your account": "Створи акаунт",
  "01 / Your account": "01 / Твій акаунт",
  "02 / Your Moodle": "02 / Твій Moodle",
  "03 / Invitation": "03 / Запрошення",
  "Your Moodle password is stored encrypted on the server and used only to download your course files.": "Пароль від Moodle зберігається на сервері в зашифрованому вигляді й використовується лише для завантаження файлів твоїх курсів.",
  "Enter a valid email address.": "Введи коректну адресу пошти.",
  "The password needs at least 8 characters.": "Пароль має містити щонайменше 8 символів.",
  "The Moodle address must start with https://": "Адреса Moodle має починатися з https://",
  "Enter your Moodle login and password.": "Введи логін і пароль від Moodle.",
  "Creating account…": "Створення акаунта…",
  "This email is already registered. Go back and log in instead.": "Ця пошта вже зареєстрована. Повернись і увійди.",
  "The invite code is not valid.": "Недійсний код запрошення.",
  "Log in": "Увійти",
  "Welcome back": "З поверненням",
  "Logging in…": "Вхід…",
  "Wrong email or password.": "Невірна пошта або пароль.",
  "Back": "Назад",
  "Back to chat": "Назад до чату",
  "Back to settings": "Назад до налаштувань",

  // setup
  "First-time setup": "Перше налаштування",
  "Setting things up": "Налаштовуємо все",
  "This takes a few minutes the first time. You can close this panel; it continues on the server.": "Перший раз це займає кілька хвилин. Можеш закрити панель — процес триває на сервері.",
  "Account created": "Акаунт створено",
  "Connecting to Moodle": "Підключення до Moodle",
  "Downloading your course files": "Завантаження файлів курсів",
  "Indexing files for search": "Індексація файлів для пошуку",
  "Start chatting now": "Почати чат зараз",
  "You can already ask questions. Answers get better as more files are indexed.": "Вже можна ставити запитання. Відповіді стануть кращими, коли проіндексується більше файлів.",
  "Connection problem": "Проблема з підключенням",
  "Moodle didn't accept these details": "Moodle не прийняв ці дані",
  "Downloading your files failed": "Не вдалося завантажити файли",
  "Check the address, login and password, then try again.": "Перевір адресу, логін і пароль та спробуй ще раз.",
  "Moodle may be unavailable right now. You can try again.": "Можливо, Moodle зараз недоступний. Спробуй ще раз.",
  "Try again": "Спробувати ще раз",

  // chat
  "Chat": "Чат",
  "Timeline": "Календар",
  "Updates": "Оновлення",
  "New chat": "Новий чат",
  "New conversation": "Нова розмова",
  "Ask about your courses…": "Запитай про свої курси…",
  "Ask about your courses": "Запитай про свої курси",
  "Their structure, their rules, or any topic from your materials.": "Про їхню структуру, правила чи будь-яку тему з матеріалів.",
  "Message": "Повідомлення",
  "Send": "Надіслати",
  "Conversations": "Розмови",
  "Thinking": "Думаю",
  "Thinking…": "Думаю…",
  "Retry": "Повторити",
  "Copy": "Копіювати",
  "Copied": "Скопійовано",
  "Rename": "Перейменувати",
  "Delete": "Видалити",
  "Delete?": "Видалити?",
  "Close": "Закрити",
  "Conversation name": "Назва розмови",
  "No conversations yet.": "Розмов ще немає.",
  "Yesterday": "Вчора",
  "Previous 7 days": "Останні 7 днів",
  "Older": "Раніше",
  "Moodle isn't connected. ": "Moodle не підключено. ",
  "Fix connection": "Виправити підключення",
  "Connecting to Moodle and downloading your files…": "Підключаємось до Moodle і завантажуємо файли…",
  "Indexing your files ({done}/{total}). Answers may be incomplete for now.": "Індексуємо файли ({done}/{total}). Поки що відповіді можуть бути неповними.",
  "AI can make mistakes. Check important details in your course materials.": "ШІ може помилятися. Перевіряй важливі деталі в матеріалах курсу.",
  "What courses do I have?": "Які в мене курси?",
  "Show me the structure of one of my courses": "Покажи структуру одного з моїх курсів",
  "What are the grading rules and how do I pass?": "Які правила оцінювання і як отримати залік?",
  "Explain a topic from my latest lecture": "Поясни тему з моєї останньої лекції",

  // settings
  "Settings": "Налаштування",
  "Account": "Акаунт",
  "Language": "Мова",
  "Re-sync course materials": "Синхронізувати матеріали курсів",
  "Change credentials and reconnect": "Змінити дані та перепідключитись",
  "Re-sync course materials?": "Синхронізувати матеріали курсів?",
  "SHARD will check Moodle for new and changed files and index them. This can take several minutes, and answers may be incomplete until it finishes.": "SHARD перевірить Moodle на нові та змінені файли й проіндексує їх. Це може тривати кілька хвилин, а відповіді можуть бути неповними, поки це не завершиться.",
  "Re-sync": "Синхронізувати",
  "Starting…": "Запуск…",
  "Re-sync started. You can keep chatting meanwhile.": "Синхронізацію запущено. Можеш далі спілкуватись.",
  "Change Moodle credentials?": "Змінити дані Moodle?",
  "You'll enter new Moodle details and SHARD will reconnect with them. Files already downloaded and your conversations are kept.": "Ти введеш нові дані Moodle, і SHARD підключиться з ними. Уже завантажені файли та розмови залишаться.",
  "Continue": "Продовжити",
  "Cancel": "Скасувати",
  "Log out": "Вийти",
  "Change credentials": "Змінити дані",
  "Save and reconnect": "Зберегти й перепідключитись",
  "Files that are already downloaded stay. New files are fetched with the new details.": "Уже завантажені файли залишаються. Нові файли завантажуватимуться з новими даними.",
  "Can't reach the server": "Немає зв'язку з сервером",
  "Your session expired. Please log in again.": "Сеанс завершився. Увійди ще раз.",

  // timeline
  "Month": "Місяць",
  "List": "Список",
  "Refresh": "Оновити",
  "Today": "Сьогодні",
  "Overdue": "Прострочено",
  "Next 7 days": "Найближчі 7 днів",
  "Later": "Пізніше",
  "Done": "Виконано",
  "Hidden": "Приховано",
  "View": "Вигляд",
  "Previous month": "Попередній місяць",
  "Next month": "Наступний місяць",
  "Show again": "Показати знову",
  "Ask SHARD": "Спитати SHARD",
  "Open in Moodle": "Відкрити в Moodle",
  "Hide": "Приховати",
  "Submitted": "Здано",
  "Nothing due": "Нічого не горить",
  "No deadlines yet": "Дедлайнів ще немає",
  "Assignments and quizzes you still have to hand in will show up here. SHARD checks Moodle regularly.": "Тут з'являтимуться завдання й тести, які ще треба здати. SHARD регулярно перевіряє Moodle.",
  "Deadlines appear after the first Moodle check, which runs when your files finish syncing.": "Дедлайни з'являться після першої перевірки Moodle, коли завершиться синхронізація файлів.",
  "Nothing due this day.": "На цей день нічого немає.",
  "Deadlines": "Дедлайни",
  "{n} overdue": "{n} прострочено",
  "{n} due in the next 7 days": "{n} дедлайнів на найближчі 7 днів",
  "{n} due": "{n} дедлайнів",
  "Timeline refreshed.": "Календар оновлено.",
  "Loading…": "Завантаження…",
  "No updates yet": "Оновлень ще немає",
  "New deadlines, moved dates and Moodle notifications show up here after each sync.": "Нові дедлайни, перенесені дати та сповіщення Moodle з'являтимуться тут після кожної синхронізації.",
  "New deadline": "Новий дедлайн",
  "Deadline moved": "Дедлайн перенесено",
  "in {x}": "через {x}",
  "{x} ago": "{x} тому",
  "What do I need to do for \"{title}\" in {course}? Summarise the task and what I should prepare.": "Що мені потрібно зробити для «{title}» у курсі «{course}»? Коротко опиши завдання і що слід підготувати.",

  // notifications
  "Due soon: {title}": "Скоро дедлайн: {title}",
  "Due {when}": "Дедлайн {when}",

  // server messages
  "The server is out of date and doesn't support this yet. Update and restart the server.": "Сервер застарів і ще не підтримує цього. Онови та перезапусти сервер.",
  "Can't reach the server. Check your connection and the server address.": "Немає зв'язку з сервером. Перевір з'єднання та адресу сервера.",
  "Access to the server was not allowed.": "Доступ до сервера не надано.",
  "Missing or invalid token": "Відсутній або недійсний токен",
  "Conversation not found": "Розмову не знайдено",
  "Deadline not found": "Дедлайн не знайдено",
  "Moodle is still connecting. Try again in a moment.": "Moodle ще підключається. Спробуй за хвилину.",
  "The language model request failed. Try again.": "Не вдалося звернутися до мовної моделі. Спробуй ще раз.",
  "Moodle sync is not set up for this account yet (status must be 'active')": "Синхронізацію Moodle для цього акаунта ще не налаштовано",
};

const DICTIONARIES = { en: {}, uk: UK };

export const LANGUAGES = [["en", "English"], ["uk", "Українська"]];

let current = "en";

export function detectLanguage() {
  return (navigator.language || "").toLowerCase().startsWith("uk") ? "uk" : "en";
}

export function setLanguage(code) {
  current = DICTIONARIES[code] ? code : "en";
  // The background worker has no document.
  if (typeof document !== "undefined") document.documentElement.lang = current;
}

export const getLanguage = () => current;
export const dateLocale = () => (current === "uk" ? "uk-UA" : "en-GB");

export function t(text, vars) {
  const translated = DICTIONARIES[current][text] ?? text;
  return vars ? translated.replace(/\{(\w+)\}/g, (_, key) => vars[key] ?? "") : translated;
}

// "3 days" / "3 дні" / "5 днів"
export function days(count) {
  if (current !== "uk") return `${count} day${count === 1 ? "" : "s"}`;
  const last = count % 10;
  const form = count % 100 >= 11 && count % 100 <= 14 ? "днів" : last === 1 ? "день" : last >= 2 && last <= 4 ? "дні" : "днів";
  return `${count} ${form}`;
}

export const minutes = (count) => `${count} ${current === "uk" ? "хв" : "min"}`;
export const hours = (count) => `${count} ${current === "uk" ? "год" : "h"}`;
