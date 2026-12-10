(() => {
  const get = (id) => document.getElementById(id);
  const number = new Intl.NumberFormat("pt-BR");
  const money = new Intl.NumberFormat("pt-BR", {style:"currency", currency:"BRL"});
  const fillList = (listId, panelId, rows) => {
    const list = get(listId);
    list.replaceChildren(...rows.map(([label, value]) => {
      const item = document.createElement("li");
      const name = document.createElement("span");
      const detail = document.createElement("strong");
      name.textContent = label;
      detail.textContent = value;
      item.append(name, detail);
      return item;
    }));
    get(panelId).hidden = rows.length === 0;
    return rows.length > 0;
  };
  const renderExtras = (data) => {
    const items = (data?.items || []).map((item) => [item.name, number.format(item.quantity)]);
    const tables = (data?.tables || []).map((table) => [table.name, `${number.format(table.occupied)} ocupados · ${number.format(table.free)} livres · ${number.format(table.seats)} lugares`]);
    const prizes = (data?.prizes || []).map((prize) => [`${prize.position}º lugar`, money.format(prize.value)]);
    const shown = [fillList("tournamentItems", "tournamentItemsPanel", items), fillList("tournamentTables", "tournamentTablesPanel", tables), fillList("tournamentPrizes", "tournamentPrizesPanel", prizes)];
    get("tournamentExtras").hidden = !shown.some(Boolean);
  };
  const labels = {running:"Em andamento",paused:"Pausado",break:"Intervalo",ended:"Encerrado"};
  let snapshot = null, received = 0, connected = false, busy = false;
  const set = (id, value) => { get(id).textContent = value; };
  const clearBoard = () => {
    set("tournamentName", "");
    set("tournamentState", "");
    set("tournamentClockLabel", "Tempo restante no nível");
    set("tournamentClock", "00:00");
    set("tournamentLevel", "");
    set("tournamentNotice", "");
    set("tournamentBlinds", "");
    set("tournamentAnte", "");
    set("tournamentPlayers", "");
    set("tournamentAverage", "");
    set("tournamentBuyIn", "—");
    renderExtras(null);
    set("tournamentBreakTime", "—");
    set("tournamentBreakCountdown", "—");
    set("tournamentNote", "");
    set("tournamentUpdated", "");
  };
  function tick() {
    if (!snapshot || snapshot.status === "idle") return;
    const counting = ["running", "break"].includes(snapshot.status);
    const remaining = Math.max(0, Math.ceil(snapshot.remaining_seconds - (counting ? (performance.now() - received) / 1000 : 0)));
    set("tournamentClock", connected ? `${String(Math.floor(remaining / 60)).padStart(2,"0")}:${String(remaining % 60).padStart(2,"0")}` : "—");
    const breakRemaining = snapshot.break_in_seconds == null ? null : Math.max(0, Math.ceil(snapshot.break_in_seconds - (counting ? (performance.now() - received) / 1000 : 0)));
    if (breakRemaining == null) {
      set("tournamentBreakCountdown", "—");
    } else {
      const hours = Math.floor(breakRemaining / 3600);
      const minutes = Math.floor((breakRemaining % 3600) / 60);
      set("tournamentBreakCountdown", hours ? `${hours}h ${String(minutes).padStart(2, "0")}min` : `${minutes} min`);
    }
    set("tournamentNotice", !connected ? "Reconectando para confirmar o tempo." : snapshot.status === "ended" ? "Torneio encerrado pela organização." : snapshot.status === "paused" ? "Relógio pausado pela organização." : remaining === 0 ? "Tempo esgotado. Aguardando atualização da organização." : snapshot.status === "break" ? "Os jogadores estão em intervalo." : "Acompanhe as informações da mesa de organização.");
  }
  async function sync() {
    if (busy || document.hidden) return;
    busy = true;
    try {
      const response = await fetch("/api/tournament", {cache:"no-store", signal:AbortSignal.timeout(8000)});
      if (!response.ok) throw new Error();
      snapshot = await response.json();
      received = performance.now();
      connected = true;
      if (snapshot.status === "ended") {
        snapshot = null;
        clearBoard();
        get("tournamentEmpty").hidden = false;
        get("tournamentBoard").hidden = true;
        get("tournamentRetry").hidden = true;
        set("tournamentConnection", "Torneio encerrado. Aguardando próxima publicação.");
        return;
      }
      const idle = snapshot.status === "idle";
      if (idle) clearBoard();
      get("tournamentEmpty").hidden = !idle;
      get("tournamentBoard").hidden = idle;
      get("tournamentRetry").hidden = true;
      set("tournamentConnection", idle ? "Aguardando publicação da organização." : "Conectado · atualização automática");
      if (!idle) {
        set("tournamentName", snapshot.name);
        set("tournamentState", labels[snapshot.status]);
        set("tournamentClockLabel", snapshot.status === "break" ? "Tempo restante no intervalo" : "Tempo restante no nível");
        set("tournamentLevel", `Nível ${snapshot.level}`);
        set("tournamentBlinds", `${number.format(snapshot.small_blind)} / ${number.format(snapshot.big_blind)}`);
        set("tournamentAnte", number.format(snapshot.ante));
        set("tournamentPlayers", `${number.format(snapshot.players)} / ${number.format(snapshot.entries)}`);
        set("tournamentAverage", snapshot.average_stack ? number.format(snapshot.average_stack) : "Não informado");
        set("tournamentBuyIn", snapshot.buy_in ? money.format(snapshot.buy_in) : "—");
        renderExtras(snapshot);
        const breakTime = snapshot.break_time || (snapshot.break_at ? new Date(snapshot.break_at * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "—");
        set("tournamentBreakTime", breakTime);
        set("tournamentBreakCountdown", snapshot.minutes_until_break == null ? "—" : "calculando…");
        set("tournamentNote", snapshot.note);
        set("tournamentUpdated", `Publicado pela organização em ${new Date(snapshot.updated_at * 1000).toLocaleString("pt-BR")}`);
      }
    } catch {
      connected = false;
      if (!snapshot) {
        clearBoard();
        get("tournamentEmpty").hidden = false;
        get("tournamentBoard").hidden = true;
      }
      set("tournamentConnection", "Conexão indisponível. Tentando novamente; os últimos dados podem estar desatualizados.");
      get("tournamentRetry").hidden = false;
    } finally { busy = false; tick(); }
  }
  get("tournamentRetry").addEventListener("click", sync);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { connected = false; tick(); sync(); } });
  window.addEventListener("online", sync);
  window.addEventListener("offline", () => { connected = false; set("tournamentConnection", "Sem conexão. Os últimos dados podem estar desatualizados."); tick(); });
  setInterval(tick,1000);
  setInterval(sync,5000);
  sync();
})();
