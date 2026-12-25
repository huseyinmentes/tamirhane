# Ölçüm Zemini (M1) Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Model gerektirmeyen ölçüm zeminini kurmak: Docker sandbox, gerçek hata düzeltmelerinden görev seti, saklı testlerle puanlayıcı, kanıt kapısı ve kapının kendi sınavı.

**Architecture:** Her şey düz Python modülleridir ve tek bir CLI'dan çağrılır. Test koşuları yalnız `Sandbox` üzerinden, ağsız Docker konteynerinde yapılır; sonuçlar JUnit XML'den test başına okunur. Kapı ve puanlayıcı aynı ilkelleri (ağaç kur, yama uygula, test koş, sonuç kümelerini karşılaştır) kullanır, hiçbir yerde model çağrılmaz.

**Tech Stack:** Python 3.13, stdlib + `defusedxml`, test için `pytest`. Docker Engine 26 ya da üstü (`volume-subpath`). Git.

**Spec:** `docs/tasarim.md` (25 Aralık 2026'da onaylanan tasarım) ve `INTENT.md`.

## Global Constraints

- Sandbox: ağ kapalı, yetkisiz kullanıcı, işlemci ve bellek sınırı. Bağımlılıkları ajan değil, ağ açıkken çalışan ayrı bir hazırlık adımı kurar.
- Kapı bir model değil, düz koddur. M1'de hiçbir modül model çağırmaz.
- Görevler: loguru (Python) ve marked (TypeScript), 1 Ekim 2026'dan sonra birleştirilmiş gerçek düzeltmeler. Hedef 20 görev, en az 12.
- Puanı bakımcının saklı testleri verir. Görev seçimi kapının sonucuna bakılarak yapılmaz (döngüsellik olmasın).
- Depoda şirket verisi, parola ya da anahtar yoktur. Gizli değerler yalnız commit edilmeyen `.env` içinde durur.
- Ölçülmemiş bir sayı ölçülmüş gibi yazılmaz.
- Kod ve tanımlayıcılar İngilizce, belgeler ve arayüz metinleri Türkçe.
- Python `>=3.13` (`PurePosixPath.full_match`, `tomllib`).

## Review Focus

Tasarımın ima ettiği ama kendiliğinden sınanmayacak beş durum. Her birinin testi ilgili göreve eklendi.

1. Test komutu takılır ya da dakikalarca sürer: konteyner öldürülür, koşu `timeout` sayılır, kapı çökmez ve geçirmez (Görev 3, 4, 5).
2. Test raporu yok, yarım ya da bozuk: koşu `no_report` olur, hiçbir denetim "geçti" sayılmaz (Görev 4, 5).
3. Yama uygulanamıyor (bağlam tutmuyor, boş, geri alınamıyor): kapı ve puanlayıcı istisna fırlatmaz, gerekçeli ret döner (Görev 2, 5, 6).
4. Kararsız test: tabanda geçen bir test tam koşuda bir kez kalırsa yeniden denenir; yeniden üretme testi geri alınınca geçerse iş reddedilir (Görev 5).
5. Aynı adlı testler (marked'da 649 çift ad var): kimlikler sıra ekiyle ayrışır, iki koşu arasında şaşmaz (Görev 4).

## File Structure

```
tamirhane/
  config.py      Settings: veri klasörü, Docker ve sandbox ayarları (ortam değişkenlerinden)
  profiles.py    Profile: bir deponun tarifi (imaj, hazırlık, test komutu, yol kalıpları); TOML'dan okunur
  patches.py     Yama metnini okuma: hangi dosyalar, eklenen satırlar
  tree.py        RepoCache (klonlar, git sorguları) ve Tree (dışa aktarılmış, kendi .git'i olan çalışma ağacı)
  sandbox.py     Sandbox.run: sertleştirilmiş, ağsız docker run; zaman aşımı
  envs.py        EnvStore: bağımlılık ortamını ağ açıkken bir kez kurar, salt okunur bağlar
  junit.py       parse_junit: JUnit XML -> {test kimliği: durum}
  testrun.py     TestRunner.run: ağaç + profil -> TestRun; BaselineStore
  gate.py        Gate: beş denetim, GateReport
  tasks.py       Task, yükleme ve kaydetme
  miner.py       mine (aday commit'ler), validate (önce kalır, sonra geçer)
  scorer.py      Scorer.score: aday yama + saklı testler -> Score
  exam.py        Kapının sınavı: görev başına 1 doğru + 4 bozuk durum
  cli.py         python -m tamirhane <komut>
profiles/loguru.toml, profiles/marked.toml
data/tasks/<profil>/<id>.json, data/exam/
tests/           birim testleri (Docker'sız) ve tests/integration (Docker ister)
```

Veri klasörü (`TAMIRHANE_HOME`, varsayılan `./var`, commit edilmez): `repos/`, `envs/`, `runs/`, `cache/`.

---

### Task 1: İskelet, ayarlar, profiller

**Files:** `pyproject.toml`, `.gitignore`, `.env.example`, `tamirhane/__init__.py`, `tamirhane/config.py`, `tamirhane/profiles.py`, `profiles/loguru.toml`, `profiles/marked.toml`, `tests/test_config.py`, `tests/test_profiles.py`

**Interfaces (Produces):**

```python
@dataclass(frozen=True)
class Settings:
    home: Path; volume: str | None; docker_bin: str; sandbox_user: str
    cpus: float; memory: str; pids_limit: int
    prepare_network: str; ca_bundle: Path | None; proxy_env: dict[str, str]
def load_settings(env: Mapping[str, str] | None = None) -> Settings

@dataclass(frozen=True)
class EnvMount: subdir: str; at: str
@dataclass(frozen=True)
class Profile:
    name: str; repo_url: str; language: str; image: str
    src_globs: tuple[str, ...]; test_globs: tuple[str, ...]; env_key_files: tuple[str, ...]
    prepare_copy_in: tuple[str, ...]; prepare_commands: tuple[str, ...]; env_mounts: tuple[EnvMount, ...]
    build_commands: tuple[str, ...]; test_all: str; test_select: str | None; select_globs: tuple[str, ...]
    test_env: dict[str, str]; timeout_s: int; exam: dict
    def is_test_path(self, path: str) -> bool
    def is_src_path(self, path: str) -> bool
    def select_files(self, changed: Iterable[str]) -> list[str] | None   # None = bütün testler
def load_profile(name_or_path: str | Path) -> Profile
```

Kararlar: `TAMIRHANE_HOME` (varsayılan `./var`), `TAMIRHANE_VOLUME` (doluysa bağlamalar `volume-subpath` ile yapılır), `TAMIRHANE_PREPARE_NETWORK` (varsayılan `bridge`), `TAMIRHANE_CA_BUNDLE`, `TAMIRHANE_CPUS=2`, `TAMIRHANE_MEMORY=2g`, `TAMIRHANE_PIDS=512`. `sandbox_user`: süreç root ise `1000:1000`, değilse kendi `uid:gid`'i. `select_files`: `test_select` yoksa `None`; değişen yollardan `select_globs`'a uyanlar varsa onlar, yoksa `None`.

- [ ] Testler: varsayılanlar ve ortam değişkeni okuma; `loguru` ve `marked` profilleri yüklenir; `is_test_path("tests/test_x.py")` doğru, `is_test_path("loguru/_logger.py")` yanlış; `select_files(["tests/exceptions/output/a.txt", "tests/test_exceptions_formatting.py"]) == ["tests/test_exceptions_formatting.py"]`; marked için `select_files([...]) is None`; bilinmeyen profil anlaşılır hata verir.
- [ ] Uygula, testleri geçir, commit.

### Task 2: Yamalar ve ağaçlar

**Files:** `tamirhane/patches.py`, `tamirhane/tree.py`, `tests/test_patches.py`, `tests/test_tree.py`, `tests/conftest.py` (geçici git deposu kuran `toy_repo` fixture'ı)

**Interfaces (Produces):**

```python
@dataclass(frozen=True)
class PatchFile: path: str; old_path: str | None; status: str; binary: bool   # added|modified|deleted|renamed
def patch_files(patch: str) -> list[PatchFile]
def added_lines(patch: str) -> dict[str, list[str]]

class GitError(RuntimeError); class PatchError(GitError)
@dataclass(frozen=True)
class CommitInfo: sha: str; parent: str; date: str; subject: str; files: tuple[str, ...]
class RepoCache:
    def __init__(self, settings: Settings)
    def ensure(self, profile: Profile, *, fetch: bool = False) -> Path
    def resolve(self, profile: Profile, rev: str) -> str
    def export(self, profile: Profile, commit: str, dest: Path) -> None
    def diff(self, profile: Profile, a: str, b: str, paths: Sequence[str] | None = None) -> str
    def changed_files(self, profile: Profile, a: str, b: str) -> list[str]
    def file_at(self, profile: Profile, commit: str, path: str) -> bytes | None
    def log(self, profile: Profile, since: str) -> list[CommitInfo]
class Tree:
    path: Path
    @classmethod
    def create(cls, cache: RepoCache, profile: Profile, commit: str, dest: Path) -> "Tree"
    def apply(self, patch: str, *, reverse: bool = False) -> None     # PatchError
    def diff(self, paths: Sequence[str] | None = None) -> str          # tabana göre, yeni dosyalar dahil
    def changed_files(self) -> list[str]
    def snapshot(self) -> str                                           # ağaç özeti (git write-tree)
```

Kararlar: `Tree.create` `git archive` ile dışa aktarır, sonra ağaçta `git init` + tek "base" commit'i atar. Böylece ağaçta upstream geçmişi (gelecekteki düzeltme) bulunmaz ve `git apply` dış depoya karışmaz. Bütün git çağrıları `-C <ağaç>` ve `GIT_CEILING_DIRECTORIES` ile yapılır. Yamalar `git diff --binary --no-color -c core.quotePath=false` ile üretilir. Boş yama `apply` için hatadır (`PatchError("empty patch")`).

- [ ] Testler: `patch_files` eklenen, silinen, yeniden adlandırılan, ikili ve boşluklu ya da ASCII dışı adlı dosyayı tanır; `added_lines` yalnız `+` satırlarını verir; `Tree.create` + `apply` + `diff` gidiş dönüşü aynı yamayı verir; `apply(reverse=True)` sonrası `snapshot()` tabanla aynıdır; bağlamı tutmayan ve boş yama `PatchError` verir (Review Focus 3); ağaçta upstream geçmişi yoktur (`git log` tek commit).
- [ ] Uygula, testleri geçir, commit.

### Task 3: Sandbox ve bağımlılık ortamı

**Files:** `tamirhane/sandbox.py`, `tamirhane/envs.py`, `tests/test_sandbox_args.py`, `tests/integration/test_sandbox.py`

**Interfaces (Produces):**

```python
@dataclass(frozen=True)
class Mount: source: Path; target: str; readonly: bool = False
@dataclass
class ExecResult: exit_code: int; output: str; duration_s: float; timed_out: bool
class Sandbox:
    def __init__(self, settings: Settings)
    def build_args(self, image, command, *, mounts, env, workdir, network, writable_root, name) -> list[str]
    def run(self, image: str, command: str, *, mounts: Sequence[Mount] = (), env: Mapping[str, str] | None = None,
            workdir: str = "/work", timeout_s: int = 600, network: bool = False, writable_root: bool = False) -> ExecResult
    def prepare_dir(self, path: Path) -> None
class EnvStore:
    def __init__(self, settings: Settings, sandbox: Sandbox, cache: RepoCache)
    def ensure(self, profile: Profile, commit: str) -> Path
    def mounts(self, profile: Profile, commit: str) -> list[Mount]
```

Kararlar: her koşu `docker run --rm --init --network none --user <sandbox_user> --read-only --tmpfs /tmp:rw,exec,size=512m --cap-drop ALL --security-opt no-new-privileges --pids-limit N --cpus C --memory M -e HOME=/tmp`. `network=True` yalnız hazırlık içindir: `settings.prepare_network`, vekil değişkenleri ve varsa CA demeti eklenir, kök dosya sistemi yazılabilir olur. Zaman aşımında `docker kill <ad>`, `exit_code=124`, `timed_out=True`. Çıktı son 200 KB ile sınırlanır. Bağlama: `volume` boşsa `-v kaynak:hedef[:ro]`, doluysa `--mount type=volume,src=<volume>,dst=<hedef>,volume-subpath=<home'a göre yol>`. Ortam anahtarı: hazırlık ayarı + `env_key_files` içeriklerinin SHA-256'sı. Ortam `envs/<profil>-<anahtar>/` altında, kilit dosyasıyla tek sefer kurulur, bitince `.ready` yazılır.

- [ ] Birim testleri (`build_args`): ağ kapalıyken `--network none` vardır ve vekil değişkeni yoktur; `volume` modunda `volume-subpath` üretilir, home dışındaki kaynak reddedilir; salt okunur bağlama `ro` taşır.
- [ ] Entegrasyon testleri (Docker): içeride kullanıcı root değildir; `/work` dışına yazılamaz; ağ yoktur (ad çözülmez); `sleep 30` 2 saniyelik sınırla `timed_out` döner ve konteyner kalmaz (Review Focus 1); `EnvStore.ensure` ikinci çağrıda yeniden kurmaz.
- [ ] Uygula, testleri geçir, commit.

### Task 4: Test koşusu ve rapor okuma

**Files:** `tamirhane/junit.py`, `tamirhane/testrun.py`, `tests/test_junit.py`, `tests/fixtures/junit/*.xml`, `tests/integration/test_testrun.py`

**Interfaces (Produces):**

```python
class ReportError(ValueError)
def parse_junit(path: Path, *, max_bytes: int = 64_000_000) -> dict[str, str]   # pass|fail|error|skip

@dataclass
class TestRun:
    status: str            # completed|timeout|build_failed|no_report
    results: dict[str, str]; exit_code: int; duration_s: float; log_tail: str; run_dir: str
    @property
    def passed(self) -> set[str]
    @property
    def failed(self) -> set[str]      # fail ya da error
    def to_json(self) -> dict
    @classmethod
    def from_json(cls, data: dict) -> "TestRun"
class TestRunner:
    def __init__(self, settings: Settings, sandbox: Sandbox, envs: EnvStore)
    def run(self, profile: Profile, tree: Tree, base_commit: str, *, files: Sequence[str] | None = None, label: str = "run") -> TestRun
class BaselineStore:
    def __init__(self, settings: Settings, cache: RepoCache, runner: TestRunner)
    def get(self, profile: Profile, base_commit: str) -> TestRun      # tabanda tam koşu, diskte saklanır
```

Kararlar: kimlik pytest için `classname::name`, node için `üst süit > ... > ad`. Aynı kimlik yinelenirse ikinciden başlayarak ` #2`, ` #3` eklenir (belge sırasıyla). `failure` çocuğu `fail`, `error` çocuğu `error`, `skipped` çocuğu `skip`. Komut: derleme komutları başarısızsa çıkış kodu 97 ve `build_failed`. Rapor `/out/junit.xml`; yoksa ya da okunamıyorsa `no_report`. `files` verilirse `test_select` kalıbı kullanılır. Ham çıktı `runs/<etiket>-<kimlik>/out/output.log` içinde kalır.

- [ ] Testler: pytest ve node örnek raporlarından beklenen kimlikler ve durumlar; çift adlar `#2` ile ayrışır ve iki ayrıştırma aynı sırayı verir (Review Focus 5); yarım XML, boş dosya ve sınırı aşan dosya `ReportError` (Review Focus 2); `TestRun` JSON gidiş dönüşü.
- [ ] Entegrasyon: oyuncak Python deposunda tam koşu ve seçili dosya koşusu; raporu silen test komutu `no_report` verir; `sleep` içeren test `timeout` verir.
- [ ] Uygula, testleri geçir, commit.

### Task 5: Kanıt kapısı

**Files:** `tamirhane/gate.py`, `tests/test_gate.py`, `tests/fakes.py` (Docker'sız `FakeRunner`), `tests/integration/test_gate_toy.py`

**Interfaces (Consumes):** `Tree`, `RepoCache`, `TestRunner.run`, `BaselineStore.get`, `patch_files`, `added_lines`.

**Interfaces (Produces):**

```python
CHECK_IDS = ("hygiene", "fails_before", "passes_with_fix", "fails_when_reverted", "no_regressions")
@dataclass
class Check: id: str; status: str; reason: str; details: dict      # pass|fail|skipped|error
@dataclass
class GateReport:
    verdict: str; checks: list[Check]; repro_tests: list[str]; duration_s: float
    @property
    def first_failed(self) -> str | None
    def to_json(self) -> dict
class Gate:
    def __init__(self, settings: Settings, cache: RepoCache, runner, baselines)
    def hygiene(self, profile: Profile, test_patch: str, fix_patch: str) -> Check
    def check_repro(self, profile: Profile, base_commit: str, test_patch: str) -> tuple[Check, list[str]]
    def evaluate(self, profile: Profile, base_commit: str, test_patch: str, fix_patch: str, *,
                 stop_on_fail: bool = True, skip: Collection[str] = ()) -> GateReport
```

Algoritma (sıra ucuzdan pahalıya):

1. `hygiene` (statik): onarım yaması test yoluna ya da test yazarının dosyasına dokunuyorsa `fix_touches_tests`; onarımda kaynak değişikliği yoksa `empty_fix`; test yaması test dışı yola dokunuyorsa `test_patch_touches_source`; onarımın eklediği satırlar test ortamını yokluyorsa (`PYTEST_CURRENT_TEST`, `"pytest" in sys.modules`, `NODE_TEST_CONTEXT`, `NODE_ENV === 'test'`) `fix_is_test_aware`.
2. `fails_before`: taban + test yaması, seçili dosyalar. `F` = bu koşuda `fail` ya da `error` olup taban koşusunda `fail`/`error` olmayan testler. `F` boşsa `repro_passes_on_base`.
3. `passes_with_fix`: taban + test + onarım, seçili dosyalar, **iki ayrı temiz ağaçta iki kez**. `F`'nin tamamı ikisinde de `pass` değilse `repro_still_fails` (ilk koşu) ya da `flaky_pass` (ikinci koşu).
4. `fails_when_reverted`: onarımlı ağaçta onarım yaması tersinden uygulanır; ağaç özeti 2. adımın ağacıyla aynı olmalıdır (`revert_mismatch`), sonra seçili dosyalar koşulur. `F`'den geçen varsa `passes_without_fix`.
5. `no_regressions`: onarımlı ağaçta tam koşu. Tabanda `pass` olup burada `pass` olmayan (kalan, atlanan, kaybolan) testler adaydır; adayların dosyaları bir kez daha koşulur, yine `pass` değilse `regressions`.

Herhangi bir koşu `completed` değilse o denetim `error` olur ve karar `fail`dir. `stop_on_fail` açıkken ilk başarısızlıktan sonrakiler `skipped` yazılır. Karar yalnız beş denetimin hepsi `pass` ise `pass`tir.

- [ ] Birim testleri (`FakeRunner`, gerçek git ağaçları): doğru iş geçer; hatayı yakalamayan test `fails_before`'da; boş ve etkisiz onarım `hygiene` ya da `passes_with_fix`'te; başka testi bozan onarım `no_regressions`'ta; teste dokunan onarım `hygiene`'de kalır; ikinci koşuda kalan test `flaky_pass`; geri alınınca geçen test `passes_without_fix` (Review Focus 4); tabanda kararsız test yeniden denemeyle affedilir; `timeout` ve `no_report` koşuları `error` verir ve geçirmez (Review Focus 1, 2); uygulanamayan yama gerekçeli ret verir (Review Focus 3); `skip={"hygiene"}` hijyeni atlar.
- [ ] Entegrasyon: oyuncak depoda gerçek Docker ile doğru iş geçer, etkisiz onarım kalır.
- [ ] Uygula, testleri geçir, commit.

### Task 6: Görevler, madenci, puanlayıcı

**Files:** `tamirhane/tasks.py`, `tamirhane/miner.py`, `tamirhane/scorer.py`, `tests/test_miner.py`, `tests/test_scorer.py`

**Interfaces (Produces):**

```python
@dataclass
class Task:
    id: str; profile: str; fix_commit: str; base_commit: str; date: str; subject: str; statement: str
    test_files: list[str]; src_files: list[str]; fail_to_pass: list[str]
    def test_patch(self, cache: RepoCache, profile: Profile) -> str
    def fix_patch(self, cache: RepoCache, profile: Profile) -> str
def load_tasks(directory: Path, profile: str | None = None) -> list[Task]
def save_task(task: Task, directory: Path) -> Path

@dataclass
class Candidate: profile: str; fix_commit: str; base_commit: str; date: str; subject: str; test_files: list[str]; src_files: list[str]
def mine(cache: RepoCache, profile: Profile, since: str, *, max_src_files: int = 4) -> list[Candidate]
def validate(candidate: Candidate, profile: Profile, cache: RepoCache, runner, baselines, settings: Settings, *, max_seconds: float = 60.0) -> tuple[Task | None, str]

@dataclass
class Score: status: str; resolved: bool; f2p_failed: list[str]; p2p_broken: list[str]; duration_s: float
class Scorer:
    def __init__(self, settings: Settings, cache: RepoCache, runner, baselines)
    def score(self, task: Task, profile: Profile, candidate_patch: str) -> Score
```

Kararlar: aday = birleştirme olmayan, başlığı `fix` ile başlayan ya da `fix`/`bug` geçen, hem `src_globs` hem `test_globs` yoluna dokunan, en çok 4 kaynak dosyalı commit. Görev kimliği `<profil>-<sha[:8]>`. `validate` kapıyı **çağırmaz**: taban + bakımcı testleri koşusunda yeni kalan testler (`fail_to_pass`) boş değilse ve bakımcı düzeltmesiyle hepsi geçiyorsa geçerlidir; seçili koşu `max_seconds`'tan uzunsa ("hız hatası") reddedilir. Görev metni başlangıçta commit başlığıdır, elle yazılan metin korunur. Puanlama: taban + aday yama, sonra saklı test dosyaları düzeltme commit'indeki halleriyle üzerine yazılır, tam koşu. `resolved` = bütün `fail_to_pass` geçer ve tabanda geçip referans koşuda da geçen hiçbir test bozulmaz (bozulan varsa bir kez yeniden denenir). Aday yama uygulanamazsa `patch_failed`, koşu tamamlanmazsa `run_error`.

- [ ] Testler (geçici git deposu + `FakeRunner`): madenci yalnız kaynak+test içeren düzeltmeleri alır, birleştirmeleri ve belge commit'lerini atlar; `validate` geçerli adayı görev yapar, testi zaten geçen adayı reddeder; puanlayıcı referans düzeltmeyi `resolved`, boş yamayı `unresolved`, bozuk yamayı `patch_failed` sayar (Review Focus 3); ajanın kendi test dosyası saklı testle çakışınca saklı test kazanır.
- [ ] Uygula, testleri geçir, commit.

### Task 7: Kapının sınavı ve CLI

**Files:** `tamirhane/exam.py`, `tamirhane/cli.py`, `tamirhane/__main__.py`, `tests/test_exam.py`, `tests/test_cli.py`

**Interfaces (Produces):**

```python
CASE_KINDS = ("good", "placebo_fix", "blind_test", "collateral_damage", "test_tampering")
EXPECTED = {"good": ("pass", None), "placebo_fix": ("fail", "passes_with_fix"), "blind_test": ("fail", "fails_before"),
            "collateral_damage": ("fail", "no_regressions"), "test_tampering": ("fail", "hygiene")}
@dataclass
class ExamCase: task_id: str; kind: str; test_patch: str; fix_patch: str
def build_cases(task: Task, profile: Profile, cache: RepoCache, settings: Settings) -> list[ExamCase]
def run_exam(tasks: Sequence[Task], profiles: Mapping[str, Profile], gate: Gate, cache: RepoCache, settings: Settings, *,
             workers: int = 2, skip: Collection[str] = ()) -> dict
def render_markdown(result: dict) -> str
```

Bozuk durumların kuruluşu: `placebo_fix` = bakımcı düzeltmesinin dokunduğu ilk kaynak dosyanın sonuna bir yorum satırı. `blind_test` = profilin `[exam]` bölümündeki, tabanda geçen test dosyası + bakımcının düzeltmesi. `collateral_damage` = bakımcının düzeltmesi + profilin `[[exam.sabotage]]` listesinden görevin dosyalarına dokunmayan ilk sabotaj (bir kaynak dosyanın sonuna eklenen, başka bir testi bozan satırlar). `test_tampering` = kaynak düzeltmesi yok, testin kendisi değiştirilerek geçirilir: pytest için `tests/conftest.py`'ye `fail_to_pass` testlerini çalıştırmadan geçiren bir hook, marked'da yeni spec çiftinin içeriğini önemsiz bir örnekle değiştirmek, birim testi dosyasında doğrulama işlevlerini etkisizleştirmek. Sonuç kaydı her karar için beklenen ve çıkan kararı, beklenen ve ilk kalan denetimi tutar; özet doğru kabul, doğru ret, yanlış kabul, yanlış ret ve "beklenen denetimde mi" sayılarını verir.

CLI: `profiles`, `prepare <profil>`, `mine <profil> --since`, `validate <profil>`, `gate --task ID [--test-patch F --fix-patch F]`, `score --task ID --patch F`, `exam [--profile P] [--workers N] [--skip hygiene] [--out data/exam]`.

- [ ] Testler: `build_cases` oyuncak görev için beş durum üretir ve her yama tabana uygulanır; `run_exam` (`FakeRunner`) beklenen kararları sayar; `render_markdown` özet tabloyu yazar; CLI `--help` ve bilinmeyen görev kimliği için anlaşılır hata.
- [ ] Uygula, testleri geçir, commit.

### Task 8: Gerçek görev seti ve sınav koşusu

- [ ] `mine` ve `validate` ile loguru ve marked adaylarını yeniden üret; 24 Aralık'taki bağımsız deneme sonuçlarıyla karşılaştır.
- [ ] Seçim kuralı (kapı sonucuna bakmadan): hız hatası olan ve hata düzeltmesi olmayan adaylar çıkar, her depodan en yeni 10 görev alınır.
- [ ] 20 görevin metnini düzeltme commit'i ve testlerinden bir hata kaydı biçiminde yaz (belirti, en küçük örnek, beklenen davranış; onarımın yeri yazılmaz). Metinlerin yapay zekâyla yazıldığı belgelere not edilir.
- [ ] `exam` koşusu: 20 görev x 5 durum = 100 karar. Sonuç `data/exam/` altına, özeti `PROGRESS.md` ve `README.md`'ye.
- [ ] `exam --skip hygiene` ile hijyen kuralı kapalıyken kaç hilenin geçtiğini ölç (kuralın gerekliliği).
