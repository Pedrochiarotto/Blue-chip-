(() => {
  const get = (id) => document.getElementById(id);
  const number = new Intl.NumberFormat("pt-BR");
  const money = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const moneyShort = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
  const labels = { running: "Em andamento", paused: "Pausado", break: "Intervalo", ended: "Encerrado" };
  let snapshot = null, received = 0, connected = false, busy = false;
  const set = (id, value) => { get(id).textContent = value; };
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };
  const formatMoney = (value) => (Number.isInteger(value) ? moneyShort : money).format(value);

  function renderPrizes(prizes) {
    const list = prizes || [];
    get("tournamentPrizesPanel").hidden = list.length === 0;
    if (!list.length) {
      get("tournamentPodium").replaceChildren();
      get("tournamentPrizes").replaceChildren();
      return;
    }
    const total = list.reduce((sum, prize) => sum + prize.value, 0);
    set("tournamentPrizeTotal", formatMoney(total));
    set("tournamentPrizeCount", list.length === 1 ? "1 colocação premiada" : `${list.length} colocações premiadas`);
    const order = ["", "gold", "silver", "bronze"];
    get("tournamentPodium").replaceChildren(...list.slice(0, 3).map((prize) => {
      const item = el("li", `live-podium__place live-podium__place--${order[prize.position] || "other"}`);
      item.append(el("span", "live-podium__position", `${prize.position}º`), el("strong", "live-podium__value", formatMoney(prize.value)));
      return item;
    }));
    get("tournamentPrizes").replaceChildren(...list.slice(3).map((prize) => {
      const item = el("li");
      item.append(el("span", null, `${prize.position}º lugar`), el("strong", null, formatMoney(prize.value)));
      return item;
    }));
  }

  function renderExtras(data) {
    const items = data?.items || [];
    const tables = data?.tables || [];
    get("tournamentItems").replaceChildren(...items.map((entry) => {
      const item = el("li");
      item.append(el("strong", null, number.format(entry.quantity)), el("span", null, entry.name));
      return item;
    }));
    get("tournamentTables").replaceChildren(...tables.map((table) => {
      const item = el("li");
      const head = el("div", "live-tables__head");
      head.append(el("strong", null, table.name), el("span", null, `${number.format(table.occupied)} / ${number.format(table.seats)} lugares`));
      const bar = el("div", "live-tables__bar");
      const fill = el("span");
      fill.style.width = `${table.seats ? Math.min(100, (table.occupied / table.seats) * 100) : 0}%`;
      bar.append(fill);
      const foot = el("div", "live-tables__foot", `${number.format(table.occupied)} ocupados · ${number.format(table.free)} livres`);
      item.append(head, bar, foot);
      return item;
    }));
    get("tournamentItemsPanel").hidden = items.length === 0;
    get("tournamentTablesPanel").hidden = tables.length === 0;
    get("tournamentExtras").hidden = !items.length && !tables.length;
  }

  function renderNext(next) {
    get("tournamentNext").hidden = !next;
    if (!next) return;
    set("tournamentNextValue", next.is_break
      ? `Intervalo${next.minutes ? ` de ${next.minutes} min` : ""}`
      : `${number.format(next.small_blind)} / ${number.format(next.big_blind)}${next.ante ? ` · ante ${number.format(next.ante)}` : ""}`);
  }

  const clearBoard = () => {
    ["tournamentName", "tournamentState", "tournamentLevel", "tournamentNotice", "tournamentBlinds", "tournamentAnte",
      "tournamentPlayers", "tournamentAverage", "tournamentNote", "tournamentUpdated"].forEach((id) => set(id, ""));
    set("tournamentClockLabel", "Tempo restante no nível");
    set("tournamentClock", "00:00");
    set("tournamentBuyIn", "—");
    set("tournamentBreakTime", "—");
    set("tournamentBreakCountdown", "");
    get("tournamentProgress").style.width = "0%";
    renderNext(null);
    renderPrizes(null);
    renderExtras(null);
  };

  function tick() {
    if (!snapshot || snapshot.status === "idle") return;
    const counting = ["running", "break"].includes(snapshot.status);
    const passed = counting ? (performance.now() - received) / 1000 : 0;
    const remaining = Math.max(0, Math.ceil(snapshot.remaining_seconds - passed));
    set("tournamentClock", connected ? `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}` : "—");
    const total = snapshot.level_seconds || 0;
    get("tournamentProgress").style.width = total ? `${Math.min(100, Math.max(0, (1 - remaining / total) * 100))}%` : "0%";
    const breakRemaining = snapshot.break_in_seconds == null ? null : Math.max(0, Math.ceil(snapshot.break_in_seconds - passed));
    if (breakRemaining == null) {
      set("tournamentBreakCountdown", "");
    } else {
      const hours = Math.floor(breakRemaining / 3600);
      const minutes = Math.floor((breakRemaining % 3600) / 60);
      set("tournamentBreakCountdown", `em ${hours ? `${hours}h ${String(minutes).padStart(2, "0")}min` : `${minutes} min`}`);
    }
    set("tournamentNotice", !connected ? "Reconectando para confirmar o tempo."
      : snapshot.status === "ended" ? "Torneio encerrado pela organização."
      : snapshot.status === "paused" ? "Relógio pausado pela organização."
      : remaining === 0 ? "Tempo esgotado. Aguardando atualização da organização."
      : snapshot.status === "break" ? "Os jogadores estão em intervalo." : "");
  }

  function showBoard(visible) {
    get("tournamentEmpty").hidden = visible;
    get("tournamentLive").hidden = !visible;
  }

  async function sync() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const response = await fetch("/api/tournament", { cache: "no-store", signal: AbortSignal.timeout(8000) });
      if (!response.ok) throw new Error();
      snapshot = await response.json();
      received = performance.now();
      connected = true;
      get("tournamentRetry").hidden = true;
      if (snapshot.status === "ended") {
        snapshot = null;
        clearBoard();
        showBoard(false);
        set("tournamentConnection", "Torneio encerrado. Aguardando próxima publicação.");
        return;
      }
      const idle = snapshot.status === "idle";
      if (idle) clearBoard();
      showBoard(!idle);
      set("tournamentConnection", idle ? "Aguardando publicação da organização." : "Ao vivo · atualização automática");
      if (!idle) {
        set("tournamentName", snapshot.name);
        set("tournamentState", labels[snapshot.status] || "");
        get("tournamentState").dataset.status = snapshot.status;
        set("tournamentClockLabel", snapshot.status === "break" ? "Tempo restante no intervalo" : "Tempo restante no nível");
        set("tournamentLevel", snapshot.status === "break" ? "Intervalo" : `Nível ${snapshot.level}`);
        set("tournamentBlinds", `${number.format(snapshot.small_blind)} / ${number.format(snapshot.big_blind)}`);
        set("tournamentAnte", snapshot.ante ? number.format(snapshot.ante) : "—");
        set("tournamentPlayers", `${number.format(snapshot.players)} / ${number.format(snapshot.entries)}`);
        set("tournamentAverage", snapshot.average_stack ? number.format(snapshot.average_stack) : "—");
        set("tournamentBuyIn", snapshot.buy_in ? formatMoney(snapshot.buy_in) : "—");
        const breakTime = snapshot.break_time || (snapshot.break_at ? new Date(snapshot.break_at * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "—");
        set("tournamentBreakTime", breakTime);
        set("tournamentNote", snapshot.note || "");
        set("tournamentUpdated", snapshot.updated_at ? `Atualizado às ${new Date(snapshot.updated_at * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" })}` : "");
        renderNext(snapshot.status === "break" ? null : snapshot.next_level);
        renderPrizes(snapshot.prizes);
        renderExtras(snapshot);
      }
    } catch {
      connected = false;
      if (!snapshot) {
        clearBoard();
        showBoard(false);
      }
      set("tournamentConnection", "Conexão indisponível. Tentando novamente; os últimos dados podem estar desatualizados.");
      get("tournamentRetry").hidden = false;
    } finally { busy = false; tick(); }
  }

  get("tournamentRetry").addEventListener("click", sync);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { connected = false; tick(); sync(); } });
  window.addEventListener("online", sync);
  window.addEventListener("offline", () => { connected = false; set("tournamentConnection", "Sem conexão. Os últimos dados podem estar desatualizados."); tick(); });
  setInterval(tick, 1000);
  setInterval(sync, 5000);
  sync();
})();
