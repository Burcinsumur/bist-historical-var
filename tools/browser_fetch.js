// Yahoo Finance'e sunucudan erişilemeyen ortamlar için yedek veri çekme yolu.
// finance.yahoo.com'da açık bir sekmenin geliştirici konsoluna yapıştırın.
// data/tickers.csv içindeki kodları TICKERS'a koyun; çıktı prices.csv olarak iner
// (satır = tarih, sütun = hisse, değer = düzeltilmiş kapanış).
// Sonra: python main.py --prices prices.csv
const TICKERS = ["THYAO", "AKBNK", "ASELS"]; // tam liste: data/tickers.csv

const raw = {};
const queue = [...TICKERS];
async function worker() {
  while (queue.length) {
    const t = queue.shift();
    for (let attempt = 0; attempt < 3; attempt++) {
      const r = await fetch(
        `https://query1.finance.yahoo.com/v8/finance/chart/${t}.IS?range=2y&interval=1d&events=div,split`,
        { credentials: "include" });
      if (r.status === 429) { await new Promise(s => setTimeout(s, 2000 * (attempt + 1))); continue; }
      const res = (await r.json()).chart.result?.[0];
      if (!res?.timestamp) break;
      const px = (res.indicators.adjclose ?? res.indicators.quote)[0].adjclose ?? res.indicators.quote[0].close;
      raw[t] = {};
      res.timestamp.forEach((ts, i) => {
        if (px[i] > 0) raw[t][new Date((ts + 3 * 3600) * 1000).toISOString().slice(0, 10)] = px[i];
      });
      break;
    }
  }
}
await Promise.all(Array.from({ length: 6 }, worker));

const dates = [...new Set(Object.values(raw).flatMap(Object.keys))].sort();
const cols = Object.keys(raw);
const csv = ["date," + cols.join(","),
  ...dates.map(d => d + "," + cols.map(t => raw[t][d] ?? "").join(","))].join("\n");
const a = Object.assign(document.createElement("a"),
  { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: "prices.csv" });
a.click();
