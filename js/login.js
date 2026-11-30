const params = new URLSearchParams(window.location.search);
if (params.get("error") === "invalid") {
  document.getElementById("error").textContent = "Usuário ou senha incorretos";
}
