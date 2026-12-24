const audioPlayer = new Audio();
let faixaAtualId = null;

function formatTempo(seg) {
  if (!Number.isFinite(seg) || seg < 0) return "0:00";
  const m = Math.floor(seg / 60);
  const s = Math.floor(seg % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

function tocarMusica(id, titulo, artista, src, capa) {
  faixaAtualId = id;
  audioPlayer.src = src;
  audioPlayer.play().catch(() => {});

  document.getElementById("bpTitulo").textContent = titulo;
  document.getElementById("bpArtista").textContent = artista || "Artista";
  const img = document.getElementById("bpCapa");
  if (img) img.src = capa || "";

  const btn = document.getElementById("bpPlayBtn");
  if (btn) btn.textContent = "❚❚";

  fetch(`/api/play/${id}`, { method: "POST" }).catch(() => {});
}

function alternarPlayPause() {
  const btn = document.getElementById("bpPlayBtn");
  if (!audioPlayer.src) return;
  if (audioPlayer.paused) {
    audioPlayer.play().catch(() => {});
    if (btn) btn.textContent = "❚❚";
  } else {
    audioPlayer.pause();
    if (btn) btn.textContent = "▶";
  }
}

audioPlayer.addEventListener("timeupdate", () => {
  const seek = document.getElementById("bpSeek");
  const atual = document.getElementById("bpAtual");
  const total = document.getElementById("bpTotal");
  if (seek && audioPlayer.duration) {
    seek.value = (audioPlayer.currentTime / audioPlayer.duration) * 100;
  }
  if (atual) atual.textContent = formatTempo(audioPlayer.currentTime);
  if (total) total.textContent = formatTempo(audioPlayer.duration);
});

function buscarPosicao(val) {
  if (!audioPlayer.duration) return;
  audioPlayer.currentTime = (val / 100) * audioPlayer.duration;
}

function ajustarVolume(val) {
  audioPlayer.volume = parseFloat(val) || 1;
}

async function favoritar(id, btn) {
  const res = await fetch(`/api/favoritar/${id}`, { method: "POST" });
  const data = await res.json();
  if (data.ok && btn) {
    btn.classList.toggle("ativo", data.ativo);
  }
}

function partilharLink(url, titulo) {
  const fullUrl = window.location.origin + url;
  if (navigator.share) {
    navigator.share({ title: titulo, url: fullUrl }).catch(() => {});
  } else if (navigator.clipboard) {
    navigator.clipboard.writeText(fullUrl).then(() => alert("Link copiado!"));
  }
}

function preencherEdicao(item) {
  document.getElementById("form_acao").value = "editar";
  document.getElementById("midia_id").value = item.id;
  document.getElementById("titulo").value = item.titulo;
  document.getElementById("artista").value = item.artista || "";
  document.getElementById("genero").value = item.genero || "Geral";
  document.getElementById("ano").value = item.ano || 2026;
  document.getElementById("letra").value = item.letra || "";
  document.getElementById("tipo").value = item.tipo;
  document.getElementById("destaque").checked = item.destaque === 1;
  document.getElementById("publico").checked = item.publico === 1;
  document.getElementById("tituloFormAdmin").textContent = `Editar: ${item.titulo}`;
  document.getElementById("btnCancelarEdit").style.display = "inline-flex";
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function resetarFormAdmin() {
  document.getElementById("form_acao").value = "criar";
  document.getElementById("midia_id").value = "";
  document.getElementById("formMidia").reset();
  document.getElementById("tituloFormAdmin").textContent = "Publicar nova música ou vídeo";
  document.getElementById("btnCancelarEdit").style.display = "none";
}