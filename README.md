# GitHub Account Setup Automation (Opera + Proton Mail + Gmail alias recovery)

`github_signup.py` ekta Python automation script ja Opera browser use kore
**protibar ekta notun Proton Mail account** create kore, recovery email verify
kore, tarpor **oi Proton Mail diye notun GitHub account** create + launch code
verify kore.

Kono email file lagbe na — Proton Mail account-er username theke email
(`<username>@proton.me`) toiri hoy, ar recovery email hisebe logged-in Gmail-er
unique plus-alias (`<gmail-base>+<tag>@gmail.com`; <tag> = alphabet+number mixed, 2–3 chars, jemon `+a0`, `+n0`) use kora hoy.

## Notun account toiri (tab opening order)

1. Program shuru te Opera open hoye shudhu **Proton Mail signup** tab khole
   (`https://account.proton.me/mail/signup`) — `prepare_fresh_tabs_raw()`.
2. Proton-e recovery email successfully add + verify + `Back to inbox` howar
   por GitHub **home page** (`https://github.com/`) khole, tarpor home page-er
   visible **Sign up** link-e human-like click kore signup form-e jawa hoy
   (direct `https://github.com/signup` link goto kora hoy na).

> `https://temp-mail.org/en/` tab current flow-e lagbe na, tai
> `prepare_fresh_tabs_raw()`-e eta comment kora ache (purono code-e rakha ache).

> Recovery verification mail Gmail tab-e ashe (`<your-gmail>@gmail.com`), tai
> Opera profile-e Gmail login thaka lagbe.

**Proton Mail signup (prothom step, raw CDP):**
- Proton signup-er somoy Playwright connect kora hoy na (raw CDP only), karon
  Playwright/CDP detect kore Proton "potentially abusive traffic" block dey.
- Page load hole **Free plan** card select kora hoy — `select_proton_free_plan_raw()`
  card-er text diye nirdisto Free card (`Free forever` / `Up to 1 GB`,
  Unlimited/Mail Plus/Family na) khuje, tar title/indicator-e click kore, ar
  `aria-pressed="true"` / `border-primary` diye double-check kore je sotti Free
  card-i selected. (Proton default-e "Proton Unlimited (Recommended)" selected
  rakhe; select na hoye gele paid plan-e proceed na kore error dey.) Tarpor
  `Start using Proton Mail now` click kora hoy.
- Username field ta Proton-er challenge iframe-er (`Name=email`) bhitore thake;
  sekhane `generate_username()` diye **human-like email username** (**dot chara** ?
  jemon `peterward1985`; common first/last name theke: `rubelhasan`, `sumanchakraborty82`,
  `mohitnair1987`, `taslima_jahan` ityadi — random word+6 digit na) type kore
  check kora hoy je `icon-size-4 color-success` class visible hoyeche kina. Na
  hole notun username diye abar try kora hoy (up to 8 attempt)।
- Unique hole `#password` field-e `<PROTON_PASSWORD>` (`PROTON_PASSWORD`) ebong
  `#password-confirm` field-e same password deye verify kora hoy.
- Promo dialog-e `No, thanks` / `Nee, bedankt` click kora hoy.
- **CAPTCHA verification (default):** `PROTON_VERIFY_METHOD = "captcha"` hole
  Human Verification dialog-er CAPTCHA tab-er drag-puzzle OpenCV diye solve kora
  hoy: puzzle piece + target hole detect kore **natural human-like drag** —
  curved approach + puzzle dekhe pause + hover/aim micro-jitter + press & hold
  (tiny pressure jitter) + protibar random trajectory profile (`arc`, `wave`,
  `slow_start`, `slow_end`, `two_phase` pause, `undershoot_fix`,
  `overshoot_back`, `jittery`, hand tremor; ~1.3–2.2s, variable dt, random
  micro-pause) + drop point-e settle/hold + release + hand-relax cursor move;
  tarpor **Next** button-e o curved move + hover kore click (real mouse
  primary, CDP synthetic fallback same plan use kore); "Verification
  successful" ashle account creation shuru hoy.
- Email verification path (`PROTON_VERIFY_METHOD = "email"`) code-e ache kintu
  Proton Gmail plus-alias (`+1`, `+2`...) already-used diye reject kore, tai
  default captcha path-i use kora hoy.
- CAPTCHA pass hole recovery phrase checkbox `#understood-recovery-necessity`
  tick kore Continue, display name screen-e Continue, `mail.proton.me` inbox
  login complete howa porjonto wait kora hoy.
- **Welcome/onboarding dialogs:** `finish_proton_onboarding_raw()` positive/
  dismiss button (`Let's get started`, `Maybe later`, `Next`, `Use this`,
  `Skip for now`, `Close`, etc.) click korte thake jotokhon na `remaining
  modals=0` hoy. Inbox-er "Bring your emails into Proton Mail" promo card-er
  `Maybe later` আলাদাভাবে dismiss করা হয়; onboarding click শুধু modal/card-এর
  ভিতরের button-এ সীমাবদ্ধ (inbox-এর সাধারণ nav button click করে না)।
- **Hybrid click (`_raw_click_hybrid` / `_raw_click_element`):** raw-CDP page-এ
  primary trusted CDP mouse click → `verify_js` দিয়ে expected state check →
  fail করলে DOM `element.click()` fallback + verify → তারপরও fail করলে retry।
  Security center, Account recovery, Email verification row, promo dismiss
  ইত্যাদি জায়গায় এই hybrid click ব্যবহার হয়। CAPTCHA drag/Next-এ আগের মতোই
  real OS mouse (pyautogui) ব্যবহার হয় — ওখানে DOM fallback নেই।
- **Account recovery email verification:** Security center drawer button
  (`account:back-to-app` / `security-center-drawer-app-button:security-center-icon`)
  ? `Account recovery` ? `Email verification` ? `#recovery-email-input`-e
  **primary method ? temp-mail ? mail.thc.org forwarding alias**
  (`_raw_create_forwarding_alias()`): temp-mail tab theke address neya ?
  `https://mail.thc.org/console`-e domain dropdown theke **explicitly
  `revil.org`** (`ALIAS_DOMAIN`) select kore verify kora hoy
  (`_raw_thc_select_domain()`) ? Handle + Destination (temp-mail address)
  fill ? submit-er age abar `@revil.org` verify ? `Create Alias` ?
  temp-mail inbox-e asha 6-digit confirmation token ? `Confirm code` ?
  `alias created successfully` verify. Ei `handle@revil.org` alias-?
  Proton recovery email hisebe `#recovery-email-input`-e boshano hoy.
  ? `Add and verify` ? password re-auth modal ele password diye
  `Authenticate` (lagle abar `Add and verify`) ? `Verify with email` ?
  Proton verification mail forwarding-e temp-mail inbox-e ashe ? wahan theke
  `Verify email` link-er full href neya (`_raw_temp_mail_verify_link()`).
  Forwarding alias create/reject fail korle **Gmail alias fallback**:
  preferred method age (`googlemail`/`dot_plus`/`dot`/`plus`; preferred saved
  in `gmail_alias_method.txt`) ? tarpor baki gulo; link Gmail search theke neya
  hoy. Link-er `email=` param expected Proton account-er sathe na mille link
  accept kora hoy na. Tarpor Proton tab-e navigate ? `Email verified` confirm
  ? Email verification page (`/u/N/mail/recovery/email`) reload kore
  `Verified` badge confirm ? `Back to inbox` click kore expected account-er
  inbox-e land kora verify kora hoy.
- Recovery shesh hole state-e `proton_recovery_email`,
  `proton_recovery_verified: true` save hoy (status page-e `Verified` confirm
  na hoya porjonto recovery step fail kore, success log hoy na).
- **Fresh session:** protiti cycle-e (shuru ar shesh dujotei) Opera bondho kore
  **Gmail/Google login chara baki sob browser data** clear kora hoy — onno sob
  site-er cookie, storage, cache, history, sessions, saved logins, temp-mail
  data (details niche "Cycle shesh e Opera fresh" bullet-e). Tar upor
  `prepare_fresh_tabs_raw()` Proton-er sob `*.proton.me` cookie +
  `account.proton.me`, `mail.proton.me`, `mail-api.proton.me` soho sob Proton
  origin-er storage clear kore. Login, recovery, Back to inbox ebong GitHub
  mail porar somoy expected email tab-er content-e ache kina check kora hoy —
  na thakle thik `/u/N` inbox khuje neya hoy ba error dey (purono account-er
  inbox theke code pora theke bachate).

**GitHub signup (Proton Mail diye):**
- **Home page theke Sign up click:** `_click_signup_from_github_home()` age
  `https://github.com/` home page khole, lalu visible `Sign up` link
  (`header+logged+out` link preferred) e human-like mouse click kore. Direct
  `https://github.com/signup` URL-e goto korle DataDome "Access is temporarily
  restricted" dekhate pare; home theke click korle ei problem hoy na. Sign up
  click-er por signup form/challenge outer `open_github_signup()` handle kore.
- `run_github_signup_with_proton_phase()` GitHub signup form fill kore
  (`email = <username>@proton.me`), Create account click kore code screen
  porjonto ashe.
- **Proton Mail theke launch code:** code screen ready hole Playwright
  connection-ta **disconnect** kora hoy (Playwright attached thakle Proton
  Mail-er message body decrypt/load hoy na — content-iframe 0 chars theke
  jay). Tarpor `wait_github_launch_code_in_proton_raw()` raw CDP diye Proton
  Mail inbox tab khule GitHub mail (`Your GitHub launch code`) locate kore
  mail open kore, mail content (Proton-er `content-iframe` er bhitore)
  decrypt/load howa porjonto wait kore 8-digit code pore, tarpor abar
  Playwright reconnect kore GitHub tab-e code submit kore account create kore.
- Mail khola matro refresh kora hoy na; content load-er somoy dewa hoy. Notun
  GitHub mail list-e anar jonno Proton inbox page refresh kora hoy (sidebar
  refresh button click, na pawa gele `Page.reload`), ar majhe majhe category
  tab (Primary/Social/Promotions/Newsletters) full reload soho pala kore khuja
  hoy; na pele timeout-e Proton tab-er debug
  (`debug/proton_mail_timeout_*.txt/png`) save hoy.

> `mail.thc.org/console` forwarding alias-er purono code file-e ache kintu ekhon
> reachable path-e nei (Proton flow replace koreche).

## Program ki kore (protibar ekta account)

1. **Opera open + sob purano tab close**
   - Cycle shuru tei Opera bondho kore **Gmail/Google login chara sob browser
     data clear** kore (`clear_opera_profile_data()`), tarpor abar open kore;
     saved session tab clear kore dey.
   - Sob purano tab bondho kore notun 3 ta tab khole (upore bormito).
2. **Proton Mail signup + recovery verify** — Free plan → unique username →
   password → CAPTCHA solve → recovery phrase/display name → inbox login →
   onboarding dialogs dismiss → Security center → Account recovery → Email
   verification (Gmail plus-alias, Gmail theke verify link) → Back to inbox.
3. **GitHub signup (Proton Mail diye)**
   - Email = `<username>@proton.me` (human-like Proton username), Password,
     unique human-like GitHub Username (`generate_github_username()` — dot/underscore
     chara firstlast/year, first-last ityadi), Country/Region.
   - **Country/Region**: GitHub IP theke je country auto-select kore setai rakhe
     (change kore na). Field ta khali/placeholder thakle tokhon manually
     `Bangladesh` select kore.
   - `Create account` click korle ektu pause (2.5–4.5s) niye check kore
     verification options esheche naki sorasori code section e chole gyeche.
   - **Drag-side (right-slide) verification** ele kono manual kaj lagbe na —
     program nijei human-er moto solve kore: arrow button handle (button.png-er
     moto) locate kore tar **center ba ektu ashe-pashe** cursor niye **hold**
     kore, tarpor **dan dike drag** kore. Drag-er somoy mouse sorol rekha-e na
     giye human-er moto **upore-niche wave** (5–12px, 1–2 wave) kore ebong
     variable speed-e chore; seshe dan dike choto push kore release kore verify
     kore. Fail korle `DATADOME_MAX_ATTEMPTS` (4) বার chesta kore, tarpor o na
     hole abar notun kore round chalu rakhe (timeout porjonto) — manual prompt
     dey na. Handle khuje na pele captcha frame-er visible arrow button/img
     fallback scan kore.
   - **Protiti drag alada pattern:** `_make_human_drag_plan()` প্রতিবার ৯ ধরনের
     human profile (`smooth_arc`, `wave`, `tempopause`, `fast_start`, `slow_start`,
     `double_sway`, `jittery`, `short_flick`, `curved_pull`) থেকে random একটা
     বেছে নেয়; start point, hold time, duration, speed curve, up-down wave-এর
     amplitude/cycle/direction, overshoot, push distance, pause — সব আলাদা হয়।
     Recent ১০টা pattern-এর signature-এর সাথে মিললে সেটা বাদ দিয়ে নতুন pattern
     বানায়, তাই দুবার একই রকম drag হওয়ার chance খুবই কম। **Window maximize +
     single window fix:** Opera launch hoy `--start-maximized` diye;
     programmatically o window maximize kore (`maximize_opera_windows()`), ar
     `enforce_single_maximized_opera()` CDP diye extra Opera window/tab bondho
     kore main window-ke maximized rakhe (jate ek sathe 2 ta Opera window na
     khole) ebong drag-er age iframe+slider-ke
     viewport-er majhe scroll kore — tai window choto/non-fullscreen thakleo
     drag verification kaj korbe. Arkose puzzle (Visual/Audio)
     hole tokhonো Opera window-e manually solve korle program wait kore.
   - Verification pass kore form khali hoye gele program nijei sob field abar
     fill + verify kore abar submit kore (proyojone 6 round porjonto).
   - Launch code Proton Mail inbox theke niye GitHub-e submit kore; code screen
     chole gele account create successful. `account_state.json`-e
     `account_created: true`, `signup_done: true` save hoy.
   - **Tarpor ager moto baki kaj cholbe:** `run_github_post_signup_setup()`
     Playwright reconnect kore `run_account_setup()` chalay — login → natural
     browse → random order e profile / repo+file → codespace → classic token.
     Ei step-e kono somoshya hole baki sob skip kore browser data clear kora hoy
     (`rc=2`, `account_partial: true`) ebong loop rule onujayi continue kore.
4. **Login** ? GitHub signup-er por normally automatic login page-e redirect hoy;
   already login page-e thakle script setai reuse kore. Jodi redirect na hoy, tahole
   signup-er moto GitHub **home page ? visible `Sign in` link click** kore login page
   khule; UI path fail korle direct `https://github.com/login` fallback. Tarpor
   username + password diye login kore; age onno account logged in thakle logout kore
   (`run_account_setup()` er prothom step hisebe ekhoni chole).
   - Login ??? ?????? ?? **???? ??????? ???? click/navigation ????? idle** ?????
   - ???? natural browse / profile / repo / codespace / token ? ?????? ???? GitHub
     session logged-out ???? ???? (URL `github.com/login` ?? login form ???? ????)
     `ensure_github_session()` ???? ???? `GitHub session lost` error ????; ??? ????
     ??????? ???? ?? step skip, `account_partial: true` save ? browser cleanup ????
5. **Profile setup (random name + bio)** — login-er por sathe sathe kono
   settings/navigation na giye prothome **18–42 সেকেন্ড landing page scroll/look**
   করে, তারপর **৬–১৪ মিনিট random natural browsing** করে (`human_browse_session()`):
   dashboard feed scroll, Explore, Notifications, নিজের profile/repositories,
   settings appearance page দেখা, মাঝে মাঝে ২০–৬০ সেকেন্ড idle/away — কোনো
   star/follow/comment করে না। তারপর `PROFILE_NAMES` (125) ও `PROFILE_BIOS`
   (120) থেকে `random.choice()` করে name + bio set করে।
   Profile settings page এখন সরাসরি `page.goto` না করে **avatar menu → Settings →
   Public profile** click করে খোলে (UI path fail করলে direct URL fallback)।
   **Location default-e rakhe** (Bangladesh set kore na)। Update kore reload +
   public profile check kore।
    - **Setup order random (4 tasks)**: login-?? ?? profile setup, repo+file,
      codespace, token ? ?? ??? task `random.shuffle()` ????? ???????? ???? random
      order-? ???; ???? fixed order ???? ???? ???? profile-?? ??? codespace/token,
      ???? ??? token, ???? ??? repo ? ?????? permutation possible?
6. **Dashboard rest + Repository create (random name)** — repo/file task cholle age
   hole `https://github.com/dashboard` e giye 5–9 second scroll/pause kore
   somoy spend kore, tarpor `https://github.com/new` e jay. Sekhane shudhu
   `Repository name` (`REPO_NAMES` theke random) boshay; description,
   visibility, README kichui touch kore na. `Create repository` বাটনে
   `human_mouse_click()` দিয়ে mouse niye hover pause kore click kore, tarpor
   3–5 second settle wait dey (manual click-er moto). 404 / "You can't perform
   that action at this time." ashleo age **page refresh** kore dekhe (manual-e
   refresh korlei thik hoy), tarpor repo URL poll kore verify kore, na paile
   abar create chesta kore (3 attempt).
7. **Code lekha (upload na)** — repo page e `Create a new file` link (class
   `prc-Link-Link-9ZwDx`) click kore, **random file name** (`PROGRAM_FILENAMES`
   theke randomly — python.py, main.py, hello.py, demo.py, practice.py ityadi)
   likhe, code section-e protiti run-e **random/varied Python code** (14 ta
   template theke randomly) likhe `Commit changes...` button (class
   `prc-Button-Label-FWkx3`) click kore; kichu second wait kore dialog box ele
   abar same class-er button click kore commit kore. Committed content raw check
   kore verify kore. Human-like: majhe majhe comment-e choto spelling mistake
   (typo) thake.
8. **Jupyter Notebook Codespace (use → start → stop, best-effort)**
   - Shuru korar age `human_think()` diye ৪.৫–৭ সেকেন্ড "vabchi" pause নেয়।
   - `https://github.com/codespaces` → Jupyter Notebook template-er
     `Use this template` click kore.
   - Jupyter/VS Code web UI load holei (VS Code title / `codespaces-jupyter`)
     wait na kore **`https://github.com/codespaces`** e giye oi codespace-টি
     `Stop codespace` kore; reload kore verify kore row ar Active/Starting nei.
   - **Quota ses / limit / codespace open na hole ei codespace part-ta skip kore**
     porer step (classic token) chaliye jay; state-e `codespace_skipped` +
     `codespace_error` save hoy.
9. **Classic token** ? avatar menu ? Settings ? Developer settings ? Personal
   access tokens ? Tokens (classic) ? Generate new token (classic) click ???
   token page ???? (???? step fail ???? direct `/settings/tokens/new` fallback),
   ????? Note, Expiration **No expiration**, scope ???? **`codespace`**?
   Token `codespace_tokens.txt`-e save hoy (`email | username | token | note | created_at`)।
   Token-এর আগে-পরে সময়সূচি এখন **fixed নয়** — `human_varied_break()` weighted
   bucket + random uniform pick করে (প্রতিটি run-এ ভিন্ন duration ও ভিন্ন
   scroll/mouse/hover pattern):
   - Token-এর আগে rest (`TOKEN_PRE_BREAK_BUCKETS`): 8–16s / 16–28s / 28–45s /
     মাঝেমধ্যে 45–70s।
   - Token form-এর ভিতরে note লেখা (slower typing), note/scope দেখা, শেষ
     review-তে `TOKEN_FORM_SHORT_BUCKETS`, `TOKEN_SCOPES_SHORT_BUCKETS`,
     `TOKEN_SUBMIT_REVIEW_BUCKETS` (3–6s থেকে মাঝেমধ্যে 18–28s)।
   - Token সঠিকভাবে তৈরি ও verify হওয়ার পর page-এ **আরও বেশি variable সময়**
     কাটায়: `human_look_around` + `TOKEN_POST_SPEND_BUCKETS` (15–28s /
     28–45s / 45–70s / মাঝেমধ্যে 70–105s; scroll, mouse move, token row hover
     ইত্যাদি)।
10. **State** — `account_state.json`-e generated alias email key hisebe account
    info save thake (username, display_name, bio, repo, codespace, token note)।
11. **Cycle shesh e Opera fresh (Gmail login rekhe)** — sob step sothik vabe
    shesh hole Opera bondho kore **Gmail/Google login chara baki sob browser
    data** (onno sob site-er cookie, cache, history, sessions, Local/IndexedDB
    storage, saved logins, temp-mail data) muche dey. Gmail login thik rakhte
    shudhu `Local State` (cookie encryption key) ar `Default/Network/Cookies`
    SQLite DB-r Google/Gmail host-er cookie row gulo rakha hoy; baki cookie row
    delete kora hoy. Tarpor Opera abar open kore (blank start page). Kono step
    fail korle debug-er jonno Opera khola rakhe (data clear kore na).

### Network break, state detection ও modular flow (`flow/` package)

- **Internet connection break:** `flow/network.py` background watcher দিয়ে connectivity
  monitor করে। Connection চলে গেলে script auto-stop না করে `wait_for_online()` দিয়ে
  connection ফেরা পর্যন্ত wait করে (default timeout নেই), তারপর একই stage আবার try
  করে। Long wait loop-গুলোতেও offline pause যোগ করা হয়েছে যাতে deadline চলে না যায়।
- **State detect + auto resume:** script চালু হলে বা cycle fail হলে `flow/detector.py`
  open Opera-র tabs + DOM + `account_state.json` দেখে বর্তমান stage বের করে:
  `FRESH` → `PROTON_SIGNUP` → `PROTON_RECOVERY` → `GITHUB_SIGNUP` → `GITHUB_SETUP` → `COMPLETE`।
  লগে দেখায় কী আগে করা হয়েছে, কী বাকি আছে, এখন কী করবে; `account_state.json`-এও
  `flow_stage`, `flow_done_steps`, `flow_remaining_steps`, `flow_next_step` save হয়।
  উদাহরণ: Opera-তে Proton recovery page খোলা থাকলে detector বুঝে নেয় Proton account
  তৈরি হয়ে গেছে, এখন recovery email verify করে তারপর GitHub signup → setup চালাতে হবে;
  browser data clear না করে ওই state থেকেই resume করে।
- **GitHub email-code screen resume:** GitHub signup-এর launch code mail পাঠানোর পর
  `/account_verifications` code screen খোলা থাকলে detector সেটি `github_code_screen` হিসেবে
  চিনে নেয়। তখন runner নতুন signup tab খোলে না — Proton Mail inbox থেকে launch code
  এনে existing GitHub tab-এ verify করে, logged-in username resolve করে, তারপর বাকি
  setup (browse/profile/repo/codespace/token) চালিয়ে যায়।
- **Loading skeleton/offline page:** network break-এর পর Proton tab
  `Loading Proton Account` skeleton-এ আটকে থাকলে online হওয়া পর্যন্ত wait করে reload
  করে state আবার detect করা হয়।
- **Unverified recovery email resume:** Proton recovery email page-এ আগেই কোনো
  recovery email যোগ হয়ে `Unverified` অবস্থায় থাকলে (input read-only, শুধু `Verify`
  button) script নতুন alias তৈরি না করে ওই email-ই verify করে। Forwarding alias
  (`@revil.org`) হলে আগে row-এর `Verify` → `Verify with email` click করে Proton
  verification mail পাঠায় (password re-auth modal এলে Authenticate করে), তারপর
  temp-mail inbox-এ আগে আসা বা নতুন আসা Proton verify mail-এর link ব্যবহার করে,
  তারপর status page-এ `Verified` confirm করে Back to inbox যায়।
- **Verify mail ?? ??? temp-mail + alias rotation:** forwarding alias-? `Verify with
  email` click ???? ?? 180 ????????? temp-mail inbox-? Proton verification link ??
  ??? current temp-mail Delete ??? ??? ? ???? temp-mail address ? mail.thc.org-? ????
  handle/username ????? ???? forwarding alias (`@revil.org`) ???? ? Proton recovery
  email page-? `Edit` ? ???? alias ?????? `Save and verify` (password re-auth modal
  handle ??) ? ???? alias-? ???? `Verify with email` ? ???? temp-mail inbox-? link
  ????? ???? `Verify with email` request 22 ????????? ????? complete ?? ??? (Loading-?
  ???? ?????) ??????? fail ??? reload/rotation ??? ???; ???????? ??? attempt ????
- **Recovery email field focus fallback:** tab switch-এর পর hidden/background tab-এ
  raw keyboard focus miss হলে click-এর পর `document.activeElement` verify করা হয়;
  focus না হলে JS `focus()` fallback, তারপর raw typing ২ বার chesta kora হয়, tarpor
  trusted CDP `Input.insertText`, আর শেষ upay React-controlled input-এ native value
  setter + `input`/`change`/`blur` event দেওয়া হয়।
- **Password re-auth modal fallback:** recovery email add করার সময় Proton-এর
  "Verify it's you" password modal এলে `#password` field-এ click focus verify +
  JS focus fallback করা হয়, raw typing ২ বার chesta করা হয়, না হলে trusted CDP
  `Input.insertText` আর শেষ upay DOM native setter + `input`/`change` event দিয়ে
  password বসানো হয় (hidden/background tab-এ raw key event miss হলেও কাজ করে)।
  Resume-এর সময় modal আগে থেকেই খোলা থাকলে সেটিও আগে authenticate করা হয়।
- **Fresh Proton signup/login field fallback:** Proton signup-এর username
  (iframe), password, confirm password, verification email, verification code
  এবং login display-name field-এও raw typing fail হলে trusted CDP
  `Input.insertText` + DOM native setter fallback ব্যবহার করা হয়।
- **Authenticate / Verify / Back-to-inbox clicks:** password re-auth-এর
  `Authenticate`, recovery email row-এর `Verify`, `Verify with email` এবং
  `Back to inbox` click hybrid verify (CDP click → state verify → DOM fallback)
  দিয়ে করা হয়; retry path-ও একই helper ব্যবহার করে।
- **Add and verify robust click:** forwarding alias দিয়ে recovery email add করার সময়
  script আগে input value + button enabled verify করে, তারপর hybrid click (CDP click →
  state change verify → DOM `element.click()` fallback) করে। Password re-auth modal
  এলে Authenticate-এর পর modal close হওয়া পর্যন্ত wait করে, field empty হলে আবার fill
  করে `Add and verify` পুনরায় click করে। আগে single unverified CDP click fail করলে
  forwarding alias কাজ না করেও script ভুলভাবে Gmail alias fallback-এ চলে যেত।
- **Transient stage retry:** resume stage-এ non-network transient error হলে
  state আবার detect করে সর্বোচ্চ ২ বার retry করা হয় (recovery page reload সহ); তারপরও
  fail করলে Opera debug-er জন্য খোলা রেখে থামে।
- **Alada module:** flow control আলাদা folder-এ — `flow/network.py`, `flow/detector.py`,
  `flow/runner.py`, `flow/cli.py` (বিস্তারিত `flow/README.md`-এ)। `github_signup.py`-এর
  `main()` শুধু `flow.cli.main(...)` call করে; core helper/config আগের জায়গাতেই আছে।

## Setup

### Secrets (`config_local.py`)

Public repo-তে password ba Gmail base রাখা হয় না। `github_signup.py`-এর পাশে
`config_local.py` বানান (এটা `.gitignore`-এ আছে, তাই push হয় না):

```python
PASSWORD = "your-github-password"
PROTON_PASSWORD = "your-proton-password"
GMAIL_VERIFY_BASE = "your-gmail-base"
```

অথবা environment variable দিন: `GITHUB_PASSWORD`, `PROTON_PASSWORD`,
`GMAIL_VERIFY_BASE`। এছাড়া `account_state.json`, `codespace_tokens.txt`,
`emails.txt`, `gmail_*counter*.txt`, `debug/` ইত্যাদি runtime/sensitive file-ও
`.gitignore`-এ আছে — এগুলো commit/push হয় না।

```powershell
cd G:\github
python -m pip install -r requirements.txt
python github_signup.py
```

Ba `run.bat` double click korun. Start-e menu ashbe:

```
Ki korte chan?
  1 = GitHub account setup / resume chalu korun
  2 = Opera browser-er sob data clear korun (Gmail login rekhe)
  0 = Exit
Menu choice [1/2/0] (default 1):
```

- `1` (ba Enter) = GitHub account setup / resume chalu korbe; tarpor loop count jiggesh korbe:
  `Ei sompurno cycle koto bar loop korate chan? (0 = endless):`
- `2` (ba `c`/`clean`) = shudhu Opera browser-er sob data clear korbe (Gmail/Google login rekhe),
  fresh Opera open korbe, tarpor exit korbe ? kono account setup chalabe na.
- `0` (ba `q`) = exit.

- Loop count: `1` = ekbar, `3` = tinbar, `0` = **endless** (jotokhon na Ctrl+C diye stop korchen).

- `1` = ekbar, `3` = tinbar, `0` = **endless** (jotokhon na Ctrl+C diye stop korchen).
- Protiti sompurno (successful) cycle-er por **random 20-25 minute rest** (`CYCLE_REST_RANGE = (20, 25)`, protiti cycle-e alada random value) niye abar notun loop shuru korbe. Proton IP-block hole rest age-er motoi 60 minute (`PROTON_BLOCK_REST_MINUTES`) থাকবে।
- **Loop 1+ (একাধিক loop / endless) হলে:** প্রতিটি cycle-এর শেষে Opera-র data clear করে **browser সম্পূর্ণ bondho** করে দেওয়া হবে; ৪০ মিনিট rest শেষ হলে পরের cycle নিজেই **Opera আবার open করে** কাজ শুরু করবে।
- শুধু একটা loop (`1`) হলে cycle শেষে আগের মতো fresh Opera window খোলা থাকে।
- Kono cycle fail korle loop bondho hoye jabe ebong Opera debug-er jonno khola thakbe (data clear kora hobe na).
- **GitHub account toiri hoye gele pore kono step-e somoshya hole** (login/profile/repo/file/token
  fail) baki sob step skip kore **browser data clear** kora hoy; state-e `account_partial=true`,
  `last_error` save hoy, ebong loop rule onujayi rest/next cycle cholte thake.

## Config (`github_signup.py`-er ekdom upore)

| Variable | Default | Kaj |
|---|---|---|
| `PASSWORD` | `config_local.py` / env | GitHub account password (public repo-e nei) |
| `CYCLE_REST_RANGE` | `(20, 25)` | Protiti successful/aborted cycle-er por random rest (minute); tarpor abar loop |
| `COUNTRY` | `Bangladesh` | Country/Region field khali thakle manual fallback (IP auto country thakle change hoy na) |
| `THC_CONSOLE_URL` | `https://mail.thc.org/console` | Forwarding alias console |
| `TEMP_MAIL_URL` | `https://temp-mail.org/en/` | Temporary email inbox |
| `ALIAS_DOMAIN` | `revil.org` | Alias-er domain (sob somoy) |
| `PROFILE_NAMES` | 125 ta name | Random profile name list |
| `PROFILE_BIOS` | 120 ta bio | Random profile bio list |
| `REPO_NAMES` | 118 ta repo name | Random repository name list |
| `REPO_DESCRIPTIONS` | 103 ta description | Random repository description list (state-e save hoy) |
| `REPO_IS_PUBLIC` | `True` | Ekhon use hoy na (github.com/new default-i thake) |
| `REPO_ADD_README` | `False` | Repo create-r somoy README add kora hoy na |
| `PROGRAM_FILENAME` | `python.py` | Fallback/default file name |
| `PROGRAM_FILENAMES` | 20 ta name | Protiti account-e random file name (python.py, hello.py, demo.py ityadi) |
| `PROGRAM_COMMIT_MESSAGES` | 10 ta message | Random commit message list |
| `HUMAN_TYPO_PROB` | `0.65` | Comment-e choto spelling mistake howar probability |
| `PROFILE_LOCATION` | `""` | Khali = default (profile-e location set hoy na) |
| `CODESPACE_START_TIMEOUT` | `420` | Jupyter codespace start max wait (sec) |
| `TOKEN_FILE` | `codespace_tokens.txt` | Token save hobe je txt file-e |
| `ALWAYS_GENERATE_NEW_TOKEN` | `False` | `False` = saved token reuse; `True` = notun token |
| `HUMAN_LIKE_SPEED` | `True` | Slow, human-like typing + random pause (robot-fast na) |
| `HUMAN_TYPE_MIN_DELAY_MS` | `45` | Per-character minimum typing delay (ms) |
| `HUMAN_TYPE_JITTER_MS` | `50` | Per-character random extra delay (ms) |
| `HUMAN_FIELD_PAUSE_RANGE` | `(0.18, 0.45)` | Field fill-er por pause (sec) |
| `HUMAN_ACTION_PAUSE_RANGE` | `(0.45, 1.0)` | Click/action-er age-pore pause (sec) |
| `SLOW_SETUP` | `True` | Profile + repo setup-e extra "vabchi" pause (aro slow) |
| `THINK_PAUSE_RANGE` | `(3.0, 7.0)` | Field-er majhe "vabchi" pause (sec) — human thinking 3–7s |
| `THINK_LONG_PAUSE_RANGE` | `(4.5, 7.0)` | Boro step-er age "vabchi" pause (sec) |
| `THINK_TYPE_MIN_DELAY_MS` | `65` | Profile/repo field-e minimum typing delay (ms) |
| Post-login order | `random.shuffle` | `profile`, `repo+file`, `codespace`, `token` ? ???????? completely random order, ???? fixed order ??? |
| `HUMAN_LONG_BREAK_RANGE` | `(8.0, 18.0)` | Majhe majhe lomba rest (scroll/feed dekha) (sec) |
| `HUMAN_SESSION_RANGE` | `(360, 840)` | Login-er por natural browsing session (6–14 min); `(0, 0)` = bondho |
| `HUMAN_LOOK_RANGE` | `(1.2, 2.8)` | Notun page khola-r por dekhe neowa pause (sec) |
| `HUMAN_TYPO_FIX_PROB` | `0.07` | Bhul type kore backspace diye thik korar probability |

## Note

- Program run korle running Opera bondho hoye notun kore open hoy ebong protiti
  run-e sob purano tab bondho kore 3 ta notun tab khole.
- Program ekhon **human-like speed** e kaj kore: protiti character type korte
  random delay (word/punctuation pause, majhe majhe slow), click/action-er
  age-pore random pause, login-er por choto rest, ar repo code-e majhe majhe
  choto spelling mistake. Totally slow lagle `HUMAN_LIKE_SPEED = False` kore
  fast kora jay.
- **Human mouse click**: `Create account`, `Sign in`, `Update profile`,
  `Create a new file`, `Commit changes...`, `Use this template`,
  `Generate token`, `Create repository` — shob gulo curved/irregular mouse path
  + hover pause diye real mouse click kore (`human_mouse_click()`), instant
  locator.click na.
- **UI navigation**: profile-er por avatar menu theke `Dashboard`, dashboard
  theke header `+` menu-r `New repository` click kore; kaaj na korle direct URL
  fallback. Direct URL-er cheye ekhon UI click beshi.
- **Natural break/look**: notun page khola-r por `human_look_around()` scroll +
  mouse move kore page dekhe; dashboard-e `human_long_break()` 8–18s scroll
  kore somoy kate; token-er ageo arekta break.
- **Choto bhul + thik kora**: bio-r moto long field-e majhe majhe bhul letter
  type kore Backspace diye thik kore (`HUMAN_TYPO_FIX_PROB`).
- **Stealth**: `navigator.webdriver` hide init script add kora hoy.
- **Profile setup + repo create/setup aro slow ("vabchi" pause)**: `[human] ...
  (~4.5s vabchi...)` log dekhabe — form dekha, field lekhar age, field-er por,
  submit/commit-er age random **3–7 second** pause ebong profile/repo field-e
  per-character delay 65ms+. `SLOW_SETUP = False` korle ei extra pause bondho.
- **"Access is temporarily restricted" page:** eta drag verification na (slider
  nei) — DataDome/anti-bot temporary block. Program eta detect kore (`restricted`)
  drag retry bondho kore sposto error dey; bekar `no_slider` loop kore na.
- Proton recovery email-er jonno protiti account-e Gmail-er notun plus-alias
  (`<gmail-base>+<tag>@gmail.com`, <tag> = alphabet+number mixed 2–3 chars) use hoy, ar verification mail Gmail tab
  theke raw CDP diye pora hoy (`to:<alias> from:verify.proton.me "Verify your
  recovery email"` search; link-er `email=` param expected Proton account-er
  sathe match korte hobe). temp-mail domain (`indoroot.com`/`getslabel.com`)
  Proton reject korchilo, tai temp-mail recovery path bad deya hoyeche
  (purono code file-e ache).
- Captcha (DataDome / Arkose) ba device verification ele Opera window-e manually
  solve korle program nijei baki kaj chaliye jay.
- **Cycle complete hole Opera fresh (Gmail login rekhe)**: `clear_opera_profile_data()`
  Opera bondho kore `Opera Stable` profile-er Gmail/Google login chara baki sob
  data (onno site-er cookie, cache, history, sessions, Local/IndexedDB storage,
  saved logins, temp-mail data) muche dey. Gmail login thik rakhte shudhu
  `Local State` (cookie encryption key) ar `Default/Network/Cookies` SQLite
  DB-r Google/Gmail host-er cookie row gulo rakha hoy; baki sob cookie row
  delete kora hoy.
- `codespace_tokens.txt`-e asol token (ghp_...) thake — eta public korben na.
- Kono error hole `debug/` folder-e screenshot ebong page text save hoy.
