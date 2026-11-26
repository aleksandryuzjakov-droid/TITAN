const dialog = document.querySelector("#consultation");
document
  .querySelectorAll("[data-open=consultation]")
  .forEach((b) => b.addEventListener("click", () => dialog.showModal()));
dialog.querySelector(".close").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (e) => {
  if (e.target === dialog) dialog.close();
});
const menu = document.querySelector(".menu-toggle"),
  nav = document.querySelector(".nav");
menu.addEventListener("click", () => {
  const open = nav.classList.toggle("open");
  menu.setAttribute("aria-expanded", String(open));
});
nav
  .querySelectorAll("a")
  .forEach((a) =>
    a.addEventListener("click", () => nav.classList.remove("open")),
  );
document.querySelectorAll(".quote").forEach((b) =>
  b.addEventListener("click", () => {
    dialog.showModal();
    dialog.querySelector("[name=task]").value =
      `Интересует рабочее поле ${b.dataset.model} см. `;
    dialog.querySelector("[name=name]").focus();
  }),
);
const features = [
  [
    "Автоматическая ось Z",
    "Гравировочная головка отслеживает неровности поверхности камня и корректирует высоту. Это помогает сохранять равномерность гравировки и снижать риск брака.",
  ],
  [
    "Три метода гравировки",
    "Точечный, амплитудный и комбинированный методы позволяют выбирать способ обработки в зависимости от изображения и задачи.",
  ],
  [
    "Многослойная гравировка",
    "Несколько проходов с разной силой удара помогают создавать переходы оттенков и более выразительные портреты.",
  ],
  [
    "Режим гиперскорости",
    "Дополнительный скоростной режим пригодится для отдельных задач, например обработки текста и орнаментов при высокой загрузке.",
  ],
  [
    "Точность и механика",
    "По X и Z применяются винтовые передачи для жёсткости и точности; по Y — ременная передача для динамичного перемещения портала. В конструкции также заявлены алюминиевая рама и линейные направляющие.",
  ],
  [
    "Продолжение после отключения",
    "После восстановления питания станок позволяет продолжить работу с точки остановки, не начиная задание заново.",
  ],
  [
    "WEBENS, Wi-Fi и USB",
    "Фирменная программа используется для подготовки изображений, настройки параметров и управления гравировкой. Предусмотрены Wi-Fi и USB-подключение.",
  ],
];
const tabs = [...document.querySelectorAll(".feature-item")];
function selectFeature(i) {
  tabs.forEach((t, n) => t.setAttribute("aria-selected", String(i === n)));
  document.querySelector("#feature-title").textContent = features[i][0];
  document.querySelector("#feature-copy").textContent = features[i][1];
}
tabs.forEach((t, i) => {
  t.addEventListener("mouseenter", () => selectFeature(i));
  t.addEventListener("focus", () => selectFeature(i));
  t.addEventListener("click", () => selectFeature(i));
});
document.querySelector("#consult-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  const button = form.querySelector("button[type=submit]");
  const d = new FormData(form);
  button.disabled = true;
  try {
    const csrfResponse = await fetch("/api/csrf", { credentials: "same-origin" });
    const { csrf } = await csrfResponse.json();
    const response = await fetch("/api/requests", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify({
        name: d.get("name"),
        phone: d.get("phone"),
        task: d.get("task"),
      }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Не удалось отправить заявку.");
    form.reset();
    dialog.close();
    window.alert("Заявка отправлена. Мы свяжемся с вами.");
  } catch (error) {
    window.alert(error.message || "Не удалось отправить заявку. Попробуйте ещё раз.");
  } finally {
    button.disabled = false;
  }
});

const revealTargets = document.querySelectorAll(
  ".content-section .container > *, .model, .feature-panel, .service-details, .contact-inner > *",
);
revealTargets.forEach((el, index) => {
  el.classList.add("reveal");
  if (el.classList.contains("model"))
    el.style.transitionDelay = `${(index % 4) * 75}ms`;
});

if ("IntersectionObserver" in window) {
  const revealObserver = new IntersectionObserver(
    (entries, observer) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.14 },
  );
  revealTargets.forEach((el) => revealObserver.observe(el));
} else {
  revealTargets.forEach((el) => el.classList.add("is-visible"));
}
const compare = document.querySelector(".compare"),
  compareRange = document.querySelector("#compare-range");
compareRange?.addEventListener("input", () =>
  compare.style.setProperty("--split", `${compareRange.value}%`),
);
document.querySelector("#finder-form")?.addEventListener("submit", (event) => {
  event.preventDefault();
  const type = document.querySelector("#work-type").value,
    volume = document.querySelector("#work-volume").value;
  let result = "130 × 70 см";
  if (type === "large") result = "180 × 90 см или 100 × 200 см";
  if (type === "mixed") result = "130 × 70 см — уточним после обсуждения задач";
  if (volume === "high" && type !== "large")
    result = "180 × 90 см — ориентировочно для большого потока";
  document.querySelector("#finder-result").textContent =
    `Предварительно рекомендуем: ${result}.`;
});
document
  .querySelector("#print-catalog")
  ?.addEventListener("click", () => window.print());
