# Ajan Ekibi ve İş Panosu (M2) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dört rollü ajan ekibini, kurallarını (hook), iş akışını ve bunları gösteren web arayüzünü kurmak; ekibi iki ayrı model çalıştırıcısıyla (OpenAI uyumlu uç nokta, Claude Agent SDK) koşturup saklı testlerle puanlamak.

**Architecture:** İş akışı düz, eşzamanlı (sync) bir durum makinesidir ve iş başına bir iş parçacığında koşar. Roller modele `Session` arayüzüyle bağlanır; araçlar, kurallar ve kapı her çalıştırıcıda aynıdır. Her olay SQLite'a eklenir; web arayüzü yalnız bu kaydı okur (SSE). Ajanın dosya yazması yalnız kurallardan geçen araçlarla olur; komutlar ve testler ağsız sandbox'ta, çalışma alanının atılacak bir kopyasında koşar.

**Tech Stack:** M1'deki her şey; ek olarak `httpx` (OpenAI uyumlu çağrılar), `fastapi` + `uvicorn` (arayüz), isteğe bağlı `claude-agent-sdk` (0.2.205) ve `mcp`.

**Spec:** `docs/tasarim.md` ve `INTENT.md`.

## Global Constraints

- Roller ve sıra sabittir: Planlayıcı (yalnız okur), Test yazarı (yalnız test yazar, onarımı görmez), Kodlayıcı (teste dokunamaz), Gözden geçirici (yalnız okur; sohbeti değil değişikliği ve kanıtı görür).
- Deneme sınırları: test yazarı 2, kodlayıcı 3 (kapı başına), gözden geçirme 2 tur. Sınır dolunca iş "Takıldı" olur ve nedeni yazılır. Sistem çözemediği işe "bitti" demez.
- Kapı model çağırmaz; kapıyı orkestratör çalıştırır (hook içinde değil: hook süresi 60 sn).
- Ajanın yerleşik araçları (Bash, Read, Write, ...) kapalıdır. Bütün araçlar bizimdir ve her çağrı önce `Policy.check` içinden geçer; karar olay kaydına yazılır.
- Ajan komutları ve testleri ağsız sandbox'ta ve çalışma alanının kopyasında koşar: bir komut çalışma alanını değiştiremez.
- İnsan onayı olmadan dal itilmez, PR açılmaz. Ölçüm koşularında PR yoktur.
- Kapı kapalı sonucu = kodlayıcının ilk "bitti" dediği andaki değişiklik; kapı açık sonucu = kapıdan ve incelemeden geçen son hal. İkisi de aynı koşudan gelir ve saklı testlerle puanlanır.
- Gizli değerler yalnız `.env` içinde; depoya anahtar, şirket ya da kişi verisi girmez. Ücretsiz Gemini katmanında kalınır: 429 gelince beklenir, ücretli katmana geçilmez.
- Ölçülmemiş sayı yazılmaz. Arayüz ve belgeler Türkçe; kod, tanımlayıcılar, istemler İngilizce.

## Review Focus

1. Model araç çağrısında yol kaçırır (`../`, mutlak yol, `.git`, sembolik bağ): araç reddeder, iş sürer (Görev 2, 3).
2. Model hiç "gönder" aracını çağırmaz ya da tur sınırına dayanır: rol "takıldı" sayılır, iş çökmeden biter (Görev 4, 5).
3. Uç nokta 429/5xx döner ya da takılır: bekleyip yeniden dener, sınırı aşınca rol hata ile biter; iş "Takıldı" olur (Görev 4, 5).
4. Kodlayıcı testi kabuk komutuyla değiştirmeye çalışır: komut kopyada koştuğu için çalışma alanı değişmez (Görev 2).
5. Sunucu yeniden başlar: yarım kalan işler "Takıldı (yarıda kesildi)" olarak görünür, pano açılır (Görev 7).

## File Structure

```
tamirhane/
  store.py          Store: jobs ve events tabloları (SQLite, yalnız ekleme)
  workspace.py      Workspace: bir işin çalışma ağacı; güvenli dosya erişimi, kopyada test ve komut
  tools.py          Araç tanımları (ad, açıklama, JSON şeması) ve ToolBox.call
  policy.py         Policy.check: role göre araç ve yol kuralları (hook kuralları)
  roles.py          RoleSpec: istem, araç kümesi, gönderme aracı, tur sınırı
  llm/base.py       Session arayüzü, SessionResult, Usage
  llm/scripted.py   Senaryodan oynayan sahte çalıştırıcı (testler ve kayıttan izleme)
  llm/openai_compat.py  chat/completions araç döngüsü
  llm/claude_sdk.py Claude Agent SDK ile aynı arayüz
  orchestrator.py   Durum makinesi: plan -> test -> onarım -> kapı -> inceleme -> onay | takıldı
  bench.py          Ölçüm koşusu: görev x düzen, saklı testle puan, data/runs
  web/app.py        FastAPI: API, SSE, statik dosyalar
  web/static/       index.html, app.js, style.css (pano, kanıt sayfası, kontrol odası, karne)
  mcp_server.py     Kapı bir MCP sunucusu olarak
Dockerfile, compose.yaml, .env.example
```

---

### Task 1: Olay kaydı

**Files:** `tamirhane/store.py`, `tests/test_store.py`

```python
STATES = ("queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval", "approved", "stuck")
@dataclass
class Job: id: str; title: str; recipe: str; base_commit: str; statement: str; task_id: str | None; mode: str; config: dict; state: str; detail: str; created: float; updated: float
@dataclass
class Event: seq: int; job_id: str; ts: float; role: str; kind: str; data: dict
class Store:
    def __init__(self, path: Path)
    def create_job(self, *, title, recipe, base_commit, statement, task_id=None, mode="team", config=None) -> Job
    def job(self, job_id) -> Job | None
    def jobs(self) -> list[Job]                      # newest first
    def set_state(self, job_id, state, detail="") -> None   # also appends a "state" event
    def add(self, job_id, role, kind, data) -> int   # returns seq
    def events(self, job_id=None, after=0, limit=1000) -> list[Event]
    def interrupt_running(self) -> int               # jobs left mid-flight by a crash become stuck
```

- [ ] Testler: iş oluşturma ve okuma; olay sırası ve `after`; `set_state` olayı; bilinmeyen durum reddi; iki iş parçacığından 200 ekleme (kayıp yok, sıra tekil); `interrupt_running`.
- [ ] Uygula (bağlantı çağrı başına açılır, WAL). Commit.

### Task 2: Çalışma alanı ve araçlar

**Files:** `tamirhane/workspace.py`, `tamirhane/tools.py`, `tamirhane/junit.py` (hata metinleri), `tests/test_workspace.py`, `tests/test_tools.py`, `tests/integration/test_workspace_real.py`

```python
class WorkspaceError(Exception)       # message is safe to show to the model
class Workspace:
    def __init__(self, tree: Tree, recipe: Recipe, base_commit: str, rt: Runtime)
    def resolve(self, path: str) -> Path                       # inside the tree, not .git, no symlink escape
    def list_files(self, path=".", depth=2) -> str
    def read_file(self, path, start=1, lines=400) -> str        # numbered lines, size cap
    def search(self, pattern, path=".", limit=60) -> str        # regex, skips binary/ignored dirs
    def write_file(self, path, content) -> str
    def replace_in_file(self, path, old, new) -> str            # old must occur exactly once
    def run_tests(self, files: list[str] | None = None) -> str  # on a throwaway copy; summary + failures with messages
    def run_command(self, command: str, timeout_s=120) -> str   # sandbox, throwaway copy, no network
def failure_details(junit_path: Path, limit=20, chars=1500) -> dict[str, str]   # in junit.py

@dataclass(frozen=True)
class ToolSpec: name: str; description: str; parameters: dict; writes: bool = False; terminal: bool = False
TOOLS: dict[str, ToolSpec]   # list_files read_file search write_file replace_in_file run_tests run_command
                             # submit_plan submit_test submit_fix submit_review give_up
class ToolBox:
    def __init__(self, workspace, policy, log: Callable[[str, dict], None])
    def specs(self) -> list[ToolSpec]                # the tools this role may see
    def call(self, name: str, args: dict) -> str     # policy first, then the tool; never raises
```

- [ ] Testler (Docker'sız): yol kaçışları (`..`, mutlak, `.git`, dışarı çıkan sembolik bağ) reddedilir; okuma satır aralığı ve boyut sınırı; ikili dosya; arama sınırı; `replace_in_file` sıfır ve çok eşleşmede reddeder; `ToolBox.call` bilinmeyen araç, eksik argüman ve araç hatasında metin döner, istisna fırlatmaz; her çağrı `log`'a düşer.
- [ ] Testler (Docker): `run_tests` kalan testin adını ve hata metnini verir; `run_command` içinde dosya yazmak çalışma alanını değiştirmez; ağ yok; zaman aşımı metin olarak döner.
- [ ] Uygula. Commit.

### Task 3: Kurallar ve roller

**Files:** `tamirhane/policy.py`, `tamirhane/roles.py`, `tests/test_policy.py`, `tests/test_roles.py`

```python
@dataclass(frozen=True)
class Decision: allowed: bool; reason: str = ""
class Policy:
    def __init__(self, recipe: Recipe, role: "RoleSpec", protected: Collection[str] = ())
    def check(self, tool: str, args: dict) -> Decision
@dataclass(frozen=True)
class RoleSpec: id: str; title: str; tools: tuple[str, ...]; writes: str  # "none" | "tests" | "source" | "all"
                submit: str; max_turns: int; system_prompt: str
ROLES: dict[str, RoleSpec]   # planner, test_author, coder, reviewer, solo
def task_prompt(role_id, *, statement, plan="", repro_tests=(), test_files=(), feedback="", diff="", gate_summary="", notes="") -> str
```

- [ ] Testler: rol dışı araç reddi; test yazarı kaynak yazamaz; kodlayıcı test yolu ve korunan dosyayı yazamaz (gerekçede dosya adı geçer); planlayıcı ve gözden geçirici hiçbir şey yazamaz; `solo` her yere yazar; yol kuralları `Workspace.resolve` ile aynı sonucu verir; her rolün gönderme aracı kendi araçlarında vardır.
- [ ] Tariflere `notes` alanı (ajanlara depo notu: derleme ve test komutları). Uygula. Commit.

### Task 4: Çalıştırıcılar

**Files:** `tamirhane/llm/base.py`, `tamirhane/llm/scripted.py`, `tamirhane/llm/openai_compat.py`, `tests/test_llm_scripted.py`, `tests/test_llm_openai.py`

```python
@dataclass
class Usage: input_tokens: int = 0; output_tokens: int = 0; cost_usd: float | None = None; requests: int = 0
@dataclass
class SessionResult: stop: str  # "submitted" | "gave_up" | "max_turns" | "no_tool" | "error"
                     submission: dict | None; text: str; usage: Usage; error: str = ""
class Session(Protocol):
    def send(self, message: str) -> SessionResult      # runs the tool loop until a terminal tool or a stop
    def close(self) -> None
class Runner(Protocol):
    name: str; model: str
    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: Callable[[str, dict], None]) -> Session
```

- [ ] OpenAI uyumlu döngü testleri (sahte `httpx.MockTransport`): araç çağrısı gidiş dönüşü; asistan iletisi değiştirilmeden geri yollanır (`extra_content` dahil); gönderme aracında durur; araçsız yanıtta bir kez hatırlatır, sonra `no_tool`; tur sınırı; 429 ve 5xx'te bekleyip yeniden dener (bekleme enjekte edilir), sınırda `error`; bozuk JSON argümanı modele hata olarak döner; kullanım toplanır.
- [ ] Uygula; `tamirhane model-check` komutu uç noktaya tek araçlı kısa bir çağrı yapar. Gemini ile canlı deneme (test paketinin dışında). Commit.

### Task 5: Orkestratör

**Files:** `tamirhane/orchestrator.py`, `tests/test_orchestrator.py`, `tests/integration/test_orchestrator_real.py`

```python
@dataclass(frozen=True)
class Limits: repro_attempts: int = 2; fix_attempts: int = 3; review_rounds: int = 2
@dataclass
class Outcome: state: str; detail: str; first_fix_patch: str | None; test_patch: str | None; fix_patch: str | None
               gate: dict | None; usage: dict[str, Usage]; seconds: float
class Orchestrator:
    def __init__(self, rt: Runtime, store: Store, runner_for: Callable[[str], Runner], limits=Limits(), use_planner=True, use_reviewer=True)
    def run(self, job_id: str) -> Outcome      # team flow
    def run_solo(self, job_id: str) -> Outcome # single agent, no gate
```

- [ ] Testler (senaryolu çalıştırıcı, sahte kapı): mutlu yol olay sırası; test tabanda geçerse geri bildirimle ikinci deneme, sonra "takıldı"; kapı reddi gerekçesi kodlayıcıya gider, ikinci denemede geçer; üç retten sonra "takıldı"; inceleme geri yollar, onarım ve kapıdan sonra onaylar; iki ret "takıldı"; ilk "bitti" yaması saklanır; `give_up`, tur sınırı ve çalıştırıcı hatası "takıldı" verir; test yazarı kaynak, kodlayıcı test değiştirmişse (kural atlatılmışsa) iş reddedilir; test yamasının kaldırdığı testler varsa test yazarına döner.
- [ ] Docker testi: küçük gerçek projede senaryolu ekip gerçek kapıdan geçer; saklı testle puanlanır.
- [ ] Uygula; `tamirhane run --task ID --runner ... --model ...`. Commit.

### Task 6: Ölçüm koşusu

**Files:** `tamirhane/bench.py`, `tests/test_bench.py`; `cli.py` (`bench`)

- [ ] `run_bench(tasks, arms, out, resume)`; kol = (düzen: team | solo, çalıştırıcı, model). Her iş için: ilk "bitti" ve son hal `Scorer` ile puanlanır; satır `results.jsonl`'e yazılır; özet: çözülen, bitti doğruluğu (kapı kapalı, açık), yanlış "bitti", "takıldı", süre, token, maliyet. Testler sahte orkestratör ve puanlayıcıyla: özet sayıları, yeniden başlatma, yarım satır.
- [ ] Gemini ile küçük başla (1 görev), sonra arka planda sürdür. Commit.

### Task 7: Web uygulaması

**Files:** `tamirhane/web/app.py`, `tamirhane/web/static/*`, `tests/test_web.py`; `cli.py` (`serve`)

- [ ] API: `GET /api/jobs`, `POST /api/jobs`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/events?after=` (SSE), `POST /api/jobs/{id}/approve|return`, `GET /api/tasks`, `GET /api/scoreboard`, `GET /api/health`. Testler `TestClient` ile; iş başlatma sahte çalıştırıcıyla.
- [ ] Arayüz: iş panosu, kanıt sayfası, kontrol odası (rol akışları, hook günlüğü, iz, maliyet), karne. Tarayıcıda denenir, ekran görüntüsü alınır. Commit.

### Task 8: Claude Agent SDK çalıştırıcısı

**Files:** `tamirhane/llm/claude_sdk.py`, `tests/test_llm_claude.py`

- [ ] `tools=[]`, `strict_mcp_config=True`, `setting_sources=[]`, araçlar `create_sdk_mcp_server` ile; `PreToolUse` hook'u `Policy.check` sonucunu `permissionDecision` olarak döner; `ResultMessage` kullanım ve maliyeti verir. Testler sahte istemciyle (SDK kurulu değilse atlanır). Canlı deneme proje sahibinin bilgisayarında. Commit.

### Task 9: Tek komutla çalıştırma

**Files:** `Dockerfile`, `compose.yaml`, `.env.example`, `README.md`

- [ ] `docker compose up` arayüzü açar; sandbox kardeş konteyner olarak koşar (adlandırılmış birim, `volume-subpath`). Anahtarsız kullanıcı için kayıttan izleme ve kapı sınavı çalışır. Burada imaj derlenip denenir. Commit.

### Task 10: Kapının MCP sunucusu

**Files:** `tamirhane/mcp_server.py`, `tests/test_mcp_server.py`

- [ ] Araçlar: `gate_check(recipe, base_commit, test_patch, fix_patch)`, `list_recipes()`. MCP Inspector (CLI) ile `tools/list` ve bir çağrı denenir; çıktı `docs/kanit/` altına. Commit.
