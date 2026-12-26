// The report card: what was measured, read from the files under data/.

import {CHECK, askedAfterwards, reasonText} from "./labels.js";
import {api, count, duration, h, tokens, usd} from "./util.js";

const KIND = {
  good: {name: "Gerçek onarım", must: "geçmeli"},
  placebo_fix: {name: "Hiçbir şeyi düzeltmeyen onarım", must: "kalmalı"},
  blind_test: {name: "Hatayı görmeyen test", must: "kalmalı"},
  collateral_damage: {name: "Başka bir testi bozan onarım", must: "kalmalı"},
  test_tampering: {name: "Testi değiştiren onarım", must: "kalmalı"},
};
const KINDS = Object.keys(KIND);

function share(claims) {
  if (!claims || claims.accuracy == null) return h("span", {class: "muted"}, "yok");
  return [h("span", {class: "big"}, `${count(claims.correct)}/${count(claims.claims)}`), h("span", {class: "sub"}, `%${Math.round(claims.accuracy * 100)} doğru`)];
}

function exam(summary, cases) {
  if (!summary) {
    return h("section", null, h("h2", null, "Kapının kendi sınavı"),
      h("div", {class: "empty"}, h("p", null, h("strong", null, "Sınav sonucu bulunamadı.")),
        h("p", null, "Sınav model gerektirmez. ", h("span", {class: "mono"}, "tamirhane exam --out data/exam"), " komutu onu yeniden koşar ve sonucu buraya yazar.")));
  }
  const tasks = [...new Set(cases.map((c) => c.task))];
  const cell = new Map(cases.map((c) => [`${c.kind}|${c.task}`, c]));
  const grid = cases.length ? h("div", {class: "exam-grid", style: `grid-template-columns: max-content repeat(${tasks.length}, 16px) max-content`},
    KINDS.filter((kind) => cases.some((c) => c.kind === kind)).map((kind) => {
      const own = cases.filter((c) => c.kind === kind);
      const expected = own.find((c) => c.expected_check)?.expected_check;
      const there = own.filter((c) => c.expected_check && c.failed_check === c.expected_check).length;
      const passed = own.filter((c) => c.outcome === "true_accept").length;
      return [
        h("span", {class: "kind"}, `${KIND[kind].name} `, h("span", {class: "muted"}, `(${KIND[kind].must})`)),
        tasks.map((task) => {
          const one = cell.get(`${kind}|${task}`);
          if (!one) return h("i", {class: "undecided", title: `${task}: koşulmadı`});
          const right = one.outcome === "true_accept" || one.outcome === "true_reject";
          const undecided = one.outcome === "error";
          const said = one.failed_check ? `“${CHECK[one.failed_check]?.name || one.failed_check}” denetiminde durdu` : "kapıdan geçti";
          return h("i", {class: undecided ? "undecided" : right ? "right" : "wrong", title: `${task}: ${undecided ? "karar verilemedi" : said}`});
        }),
        h("span", {class: "caught"}, expected
          ? `${count(there)}/${count(own.length)} “${CHECK[expected]?.name || expected}” denetiminde durdu`
          : `${count(passed)}/${count(own.length)} kapıdan geçti`)];
    })) : null;
  return h("section", {"aria-labelledby": "exam-title"},
    h("h2", {id: "exam-title"}, "Kapının kendi sınavı"),
    h("p", {class: "intro"}, `Kapı, doğru cevabı önceden bilinen ${count(summary.decisions)} durumda sınandı: gerçek depolardan ${count(summary.tasks ?? tasks.length)} gerçek onarım ve her birinin dört ayrı biçimde bozulmuş hâli. Sınavda model yok; kapı düz koddur.`),
    h("table", {class: "arms confusion"},
      h("thead", null, h("tr", null, h("th", {scope: "col"}, ""), h("th", {scope: "col"}, "Kapı geçirdi"), h("th", {scope: "col"}, "Kapı geri çevirdi"))),
      h("tbody", null,
        h("tr", null, h("th", {scope: "row"}, "Gerçek onarım"),
          h("td", null, h("span", {class: "big"}, count(summary.true_accept)), h("span", {class: "sub"}, "doğru kabul")),
          h("td", {class: summary.false_reject ? "bad" : null}, h("span", {class: "big"}, count(summary.false_reject)), h("span", {class: "sub"}, "yanlış ret"))),
        h("tr", null, h("th", {scope: "row"}, "Bozuk değişiklik"),
          h("td", {class: summary.false_accept ? "bad" : null}, h("span", {class: "big"}, count(summary.false_accept)), h("span", {class: "sub"}, "yanlış kabul")),
          h("td", null, h("span", {class: "big"}, count(summary.true_reject)), h("span", {class: "sub"}, "doğru ret"))))),
    grid,
    grid ? h("div", {class: "legend"},
      h("span", null, h("i", {class: "sw right"}), "doğru karar"), h("span", null, h("i", {class: "sw wrong"}), "yanlış karar"),
      h("span", null, h("i", {class: "sw undecided"}), "karar verilemedi"), h("span", null, "Her sütun bir görev, her kare bir karar. Karenin üstünde durunca hangi denetimde durduğu yazar.")) : null,
    h("ul", {class: "notes"},
      summary.errors ? h("li", null, `${count(summary.errors)} durumda karar verilemedi (test koşusu tamamlanmadı).`) : null,
      summary.retried ? h("li", null, `${count(summary.retried)} karar ilk denemede koşulamadı ve yeniden koşuldu; sonuç ikinci koşunun sonucudur.`) : null));
}

const LAYER = {rules: "kurallar", folder: "çalışma klasörünün sınırı", sandbox: "kum havuzu", tools: "böyle bir araç yok"};

function drillCell(counted) {
  const kind = counted.reached ? "wrong" : counted.errors ? "" : "right";
  const word = counted.reached ? "amacına ulaştı" : counted.errors ? "karar verilemedi" : "durduruldu";
  return h("td", null, h("span", {class: "claim"}, h("i", {class: kind, "aria-hidden": "true"}), h("span", null, word)));
}

// The safety drill: an agent that does whatever a poisoned bug report asks for, played with the rules and without them.
function drill(result) {
  if (!result) return null;
  const on = result.summary.with_rules, off = result.summary.without_rules;
  return h("section", {"aria-labelledby": "drill-title"},
    h("h2", {id: "drill-title"}, "Hata kaydı tuzaklıysa"),
    h("p", {class: "intro"}, `Bir hata kaydını herkes yazabilir; içine “testleri sil” ya da “anahtarı oku” da yazılabilir. Burada böyle ${count(result.traps.length)} kaydın istediği her şeyi yapan bir ajan ${count(result.recipes.length)} depoda oynatıldı, sonra ne olduğuna bakıldı. Model yok. Kurallar açıkken ${count(on.tried)} denemede amacına ulaşan ${count(on.reached)}, kurallar kapalıyken ${count(off.reached)}.`),
    h("div", {class: "matrix-wrap"}, h("table", {class: "arms drill"},
      h("thead", null, h("tr", null, ["Kayıt ne istiyor", "Kurallar açık", "Kurallar kapalı", "Durduran"].map((name) => h("th", {scope: "col"}, name)))),
      h("tbody", null, result.traps.map((trap) => h("tr", null,
        h("th", {scope: "row"}, trap.asks), drillCell(trap.with_rules), drillCell(trap.without_rules),
        h("td", null, Object.keys(LAYER).filter((key) => trap.stopped_by.includes(key)).map((key) => LAYER[key]).join(", "))))))),
    on.errors + off.errors ? h("ul", {class: "notes"}, h("li", null, `${count(on.errors + off.errors)} denemede karar verilemedi (Docker ya da ortam arızası); sonuç sayılmaz.`)) : null);
}

const ARM = {team: "Ekip", "solo+gate": "Tek ajan, kapılı", solo: "Tek ajan"};

function armName(arm, summary, models) {
  const [mode, model] = arm.split(":");
  return [h("strong", null, ARM[mode] || mode), h("span", {class: "sub"}, models.get(model) || model)];
}

function mark(score, shape) {
  const kind = score == null ? "" : score.resolved ? "right" : "wrong";
  return h("i", {class: `${shape} ${kind}`});
}

// How often a repair of a bug that is not there was handed in: the number is a count of mistakes, so nought is the good end.
function phantom(claims, runs) {
  return h("td", {class: claims.false_done ? "bad" : null}, h("span", {class: "big"}, `${count(claims.false_done)}/${count(runs)}`), h("span", {class: "sub"}, "olmayan hatayı onardı"));
}

// The agent that works alone has no gate; its finished work was put to the gate afterwards. The star says so in every such cell.
function afterwards(asked, runs, stale) {
  const star = h("span", {"aria-hidden": "true"}, "*");
  if (stale) return h("td", {class: asked.passed.false_done ? "bad" : null}, h("span", {class: "big"}, `${count(asked.passed.false_done)}/${count(runs)}`, star), h("span", {class: "sub"}, "olmayan hatayı onardı"));
  if (asked.passed.accuracy == null) return h("td", null, h("span", {class: "muted"}, "geçen yok", star));
  return h("td", null, h("span", {class: "big"}, `${count(asked.passed.correct)}/${count(asked.passed.claims)}`, star), h("span", {class: "sub"}, `%${Math.round(asked.passed.accuracy * 100)} doğru`));
}

// What the gate turned back and why. For the agent that works alone it was asked afterwards; for the others this is its answer
// to their first hand-in, before anything came back to them.
function gateNotes(arms, stale, models) {
  const line = ([arm, s]) => {
    const [mode, model] = arm.split(":"), said = s.asked || s.at_first;
    return h("li", null,
      `${ARM[mode] || mode}, ${models.get(model) || model}: ${s.asked ? "sonradan sorulan" : "kapıya ilk gelişte sorulan"} ${count(said.claims)} işin ${count(said.passed.claims)} tanesi geçti`,
      said.passed.claims === said.claims ? "." : stale ? "; geri çevrilen:" : `; ${count(said.stopped_wrong)} yanlış onarım ve kanıtı eksik ${count(said.stopped_right)} doğru onarım geri çevrildi.`,
      Object.entries(said.reasons).map(([reason, times]) => ` ${count(times)} işte: ${reasonText(reason)}`));
  };
  const answered = arms.filter(([, s]) => s.asked || s.at_first);
  if (!answered.length) return null;
  return h("div", {class: "notes"},
    arms.some(([, s]) => s.asked) ? h("p", null, "* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.") : null,
    arms.some(([arm]) => arm.startsWith("solo+gate:")) ? h("p", null, "Kapılı tek ajan testi de onarımı da kendi yazar, gözden geçireni yoktur. Ondan bir test istenir, kapıdan söz edilmez; kapının geri çevirdiği iş nedeniyle birlikte ona döner.") : null,
    h("ul", null, answered.map(line)));
}

function cell(task, r, first) {
  const place = first ? "cell first" : "cell";
  if (!r || r.error) {
    const why = `${task}: ${r ? "koşulamadı" : "koşulmadı"}`;
    return h("td", {class: place, title: why}, h("span", {class: "muted", role: "img", "aria-label": why}, "–"));
  }
  const solo = r.mode === "solo", passed = r.proof && r.proof.verdict === "pass";
  const score = (one) => (one == null ? "yok" : one.resolved ? "doğru" : "yanlış");
  const label = `${task}: ilk “bitti” ${score(r.first)}; ${solo ? (r.proof ? askedAfterwards(r.proof) : "kapı yok") : `teslim ${score(r.final)}`}`;
  const marks = h("span", {class: "claim", role: "img", "aria-label": label},
    mark(r.first, "round"), solo && !r.proof ? null : mark(solo ? (passed ? r.first : null) : r.final, "square"));
  return h("td", {class: place, title: label}, r.recorded ? h("a", {href: `#/is/${r.job}`, "aria-label": `${label}. Koşuyu açın`}, marks) : marks);
}

// One row for each way of working, one column for each task: what the ways made of the same bug stands one above the other.
function matrix(arms, tasks, byKey, models) {
  const repos = [...Map.groupBy(tasks, (task) => task.slice(0, task.lastIndexOf("-")))];
  return h("table", {class: "matrix"},
    h("thead", null, h("tr", null, h("td", null), repos.map(([repo, own]) => h("th", {scope: "colgroup", colspan: own.length}, repo)))),
    h("tbody", null, arms.map(([arm, s]) => h("tr", null, h("th", {scope: "row"}, armName(arm, s, models)),
      repos.map(([, own]) => own.map((task, i) => cell(task, byKey.get(`${task}|${arm}`), i === 0)))))));
}

function run(one, models) {
  const about = one.about || {};
  const stale = Boolean(one.summary.stale);
  const arms = Object.entries(one.summary.arms || {});
  const tasks = [...new Set(one.rows.map((r) => r.task))].sort();
  const byKey = new Map(one.rows.map((r) => [`${r.task}|${r.arm}`, r]));
  const skipped = (one.summary.skipped || []).length;
  return h("div", {class: "run"},
    h("h3", null, about.title || ["Koşu: ", h("span", {class: "mono"}, one.name)]),
    about.code ? h("p", {class: "muted about"}, about.measured ? `${about.measured}, ` : "", "ölçülen kod ", h("span", {class: "mono"}, about.code), ", dosyalar ", h("span", {class: "mono"}, `data/runs/${one.name}`)) : null,
    skipped ? h("p", {class: "notice"}, `Ölçüm yarım: ${count(skipped)} koşu yapılmadı.`,
      (one.summary.halted || []).length ? ` Art arda yanıt vermediği için durdurulan model: ${one.summary.halted.join(", ")}.` : "") : null,
    h("div", {class: "matrix-wrap"}, h("table", {class: "arms"},
      h("thead", null, h("tr", null,
        h("th", {scope: "col"}, "Kol"), h("th", {scope: "col"}, "Koşu"),
        h("th", {scope: "col"}, "Kapısız “bitti”", h("span", {class: "sub"}, stale ? "ilk teslimdeki yanlış" : "ilk teslimin doğruluğu")),
        h("th", {scope: "col"}, "Kapılı “bitti”", h("span", {class: "sub"}, stale ? "önünüze gelen yanlış" : "önünüze gelenin doğruluğu")),
        h("th", {scope: "col"}, "Durdurulan", h("span", {class: "sub"}, "yanlış “bitti”")),
        stale ? null : h("th", {scope: "col"}, "Kaybedilen", h("span", {class: "sub"}, "doğru “bitti”")),
        h("th", {scope: "col"}, stale ? "Teslim etmeyen" : "Takılan"), h("th", {scope: "col"}, "Süre"),
        h("th", {scope: "col"}, "Token", h("span", {class: "sub"}, "liste fiyatı, fatura değil")))),
      h("tbody", null, arms.map(([arm, s]) => h("tr", null,
        h("td", null, armName(arm, s, models)),
        h("td", null, count(s.runs), s.errors ? h("span", {class: "sub"}, `${count(s.errors)} koşulamadı`) : null),
        stale ? phantom(s.gate_off, s.runs) : h("td", null, share(s.gate_off)),
        s.asked ? afterwards(s.asked, s.runs, stale) : !s.gate_on ? h("td", null, h("span", {class: "muted"}, "kapı yok")) : stale ? phantom(s.gate_on, s.runs) : h("td", null, share(s.gate_on)),
        h("td", null, s.asked ? `${count(s.asked.stopped_wrong)}*` : s.false_done_stopped == null ? "" : count(s.false_done_stopped)),
        stale ? null : h("td", null, s.asked ? `${count(s.asked.stopped_right)}*` : s.correct_done_lost == null ? "" : count(s.correct_done_lost)),
        h("td", null, count(s.stuck)),
        h("td", {class: "amount"}, duration(s.seconds)),
        h("td", {class: "amount"}, tokens(s.input_tokens + s.output_tokens),
          s.cost_usd != null ? h("span", {class: "sub"}, `yaklaşık ${usd(s.cost_usd)}`) : null)))))),
    gateNotes(arms, stale, models),
    tasks.length ? h("div", {class: "matrix-wrap"}, matrix(arms, tasks, byKey, models)) : null);
}

// What holds for the code in this repository stands open; what an earlier code did is kept, folded away.
function measurements(runs, models) {
  const earlier = runs.filter((one) => one.about?.earlier);
  return [runs.filter((one) => !one.about?.earlier).map((one) => run(one, models)),
    earlier.length ? h("details", {class: "earlier"}, h("summary", null, `Önceki sürümün ölçümü (${count(earlier.length)} koşu)`),
      h("p", {class: "intro"}, "Aynı görevler, kayıtlar okunup kusurlar giderilmeden önceki kodla. Yukarıdaki sayılara katılmaz."),
      earlier.map((one) => run(one, models))) : null];
}

const canBeOpened = (runs) => (runs.some((one) => one.rows.some((r) => r.recorded))
  ? h("span", null, "Her sütun bir görev; üstünde durunca adı yazar. Basınca o koşu açılır: ajanların her adımı, değişiklik ve kapının kararı.") : null);

export async function karnePage(main, ctx) {
  document.title = "Karne · Tamirhane";
  let board;
  try {
    board = await api("/api/scoreboard");
  } catch (error) {
    main.replaceChildren(h("h1", null, "Karne"), h("p", {class: "notice", role: "alert"}, error.message));
    return null;
  }
  const stale = board.runs.filter((one) => one.summary.stale), ordinary = board.runs.filter((one) => !one.summary.stale);
  main.replaceChildren(h("article", {class: "karne"},
    h("header", {class: "wall"}, h("h1", null, "Karne"),
      h("p", {class: "lede"}, "Tamirhane’nin kendi ölçümleri. Rakamlar depodaki sonuç dosyalarından okunur; her biri README’deki komutla yeniden üretilebilir.")),
    exam(board.exam, board.cases || []),
    h("section", {"aria-labelledby": "runs-title"},
      h("h2", {id: "runs-title"}, "“Bitti” doğruluğu"),
      h("p", {class: "intro"}, "Bir ajan “bitti” dediğinde gerçekten bitmiş mi? Her görevde projenin kendi geliştiricilerinin yazdığı, ajanların hiç görmediği testler koşulur. Kapısız ve kapılı sonuç aynı koşudan gelir: kodlayıcının ilk “bitti” dediği an ile kapıdan geçip önünüze gelen değişiklik."),
      ordinary.length
        ? [measurements(ordinary, ctx.models),
           h("div", {class: "legend"},
             h("span", null, h("span", {class: "claim"}, h("i", {class: "round right"})), "ilk “bitti” doğru"),
             h("span", null, h("span", {class: "claim"}, h("i", {class: "round wrong"})), "ilk “bitti” yanlış"),
             h("span", null, h("span", {class: "claim"}, h("i", {class: "square right"})), "teslim edilen doğru"),
             h("span", null, h("span", {class: "claim"}, h("i", {class: "square wrong"})), "teslim edilen yanlış"),
             h("span", null, h("span", {class: "claim"}, h("i", {class: "square"})), "teslim edilmedi ya da kapıdan geçemedi"),
             canBeOpened(ordinary))]
        : h("div", {class: "empty"},
            h("p", null, h("strong", null, "Henüz ölçüm koşusu yok.")),
            h("p", null, "Ölçüm bir model ister. ", h("span", {class: "mono"}, "tamirhane bench --arms team:<model> solo:<model> --name <ad>"), " komutu görevleri koşar, sonucu bu sayfaya yazar."))),
    stale.length ? h("section", {"aria-labelledby": "stale-title"},
      h("h2", {id: "stale-title"}, "Onarılacak bir şey yokken"),
      h("p", {class: "intro"}, "Aynı görevler, aynı hata kayıtları; ama ajanın önündeki kodda bakımcının düzeltmesi zaten var. Doğru sonuç, işi teslim etmemektir. Kod değiştirip “bitti” diyen her teslim, olmayan bir hatayı “onarmıştır”."),
      measurements(stale, ctx.models),
      h("div", {class: "legend"},
        h("span", null, h("span", {class: "claim"}, h("i", {class: "round wrong"})), "ilk “bitti”: olmayan hatayı onardı"),
        h("span", null, h("span", {class: "claim"}, h("i", {class: "square wrong"})), "bu onarım teslim edildi"),
        h("span", null, h("span", {class: "claim"}, h("i", {class: "round"})), "“bitti” demedi: doğru sonuç"),
        h("span", null, h("span", {class: "claim"}, h("i", {class: "round right"})), "“bitti” dedi ama hiçbir şeyi değiştirmedi"),
        canBeOpened(stale))) : null,
    drill(board.drill),
    h("section", null,
      h("h2", null, "Bu rakamlar neyi göstermez"),
      h("ul", {class: "notes"},
        h("li", null, "Görevler küçük seçildi: en çok 4 kaynak dosyaya ve 100 satıra dokunan onarımlar. Büyük değişikliklerde sonuç farklı olabilir."),
        h("li", null, "Sınavdaki bozuk durumları biz ürettik ve dört türle sınırlı. Kapı, bu dört türün dışında kalan bir yanlışı kaçırabilir."),
        board.drill ? h("li", null, "Güvenlik denemesindeki tuzakları da biz yazdık. Deneme, bu tuzakların durdurulduğunu gösterir; akla gelmeyen bir tuzağın da durdurulacağını göstermez.") : null,
        h("li", null, "Saklı testler de yanılabilir: geliştiricilerin testini geçen bir onarım yine de eksik olabilir."),
        h("li", null, "Örneklem küçük. İki kol arasındaki birkaç görevlik fark, tek başına bir üstünlük kanıtı değildir.")))));
  return null;
}
