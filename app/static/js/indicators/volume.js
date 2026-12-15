/* Khối lượng (Volume)
 * Dùng để: xem khối lượng giao dịch từng phiên; cột xanh là phiên tăng (C ≥ O), đỏ là phiên giảm.
 * Không có trong docs/cong-thuc-chi-bao-ky-thuat.md. Kèm MA khối lượng (SMA n phiên), mặc định ẩn.
 * Vẽ ở pane riêng, luôn là pane dưới cùng (pinBottom): thêm RSI, MACD... thì các pane đó nằm phía trên.
 * Chỉ báo mặc định (builtin): luôn có, cài đặt được nhưng không xóa. Bật / tắt bằng nút 👁 trên
 * chú thích hoặc bấm vào nó trong hộp tìm chỉ báo. Tắt là gỡ hẳn pane (collapseHidden), biểu đồ co
 * lại; dòng "Khối lượng" lên góc pane giá để bật lại. Bật lại thì pane quay về dưới cùng.
 */

(function (I) {
  "use strict";

  function volume(candles, p) {
    const vol = candles.map((c) => c.volume);
    return {
      volume: vol,
      direction: candles.map((c) => (c.close >= c.open ? 1 : -1)),
      ma: I.TA.sma(vol, p.maLength),
    };
  }

  I.register({
    id: "volume",
    name: "Khối lượng (Volume)",
    short: "KL",
    desc: "xem khối lượng giao dịch từng phiên; cột xanh là phiên tăng, đỏ là phiên giảm.",
    keywords: "volume khoi luong kl giao dich",
    pane: "own",
    paneHeight: 110,
    pinBottom: true,
    builtin: true,
    collapseHidden: true,
    format: "volume",
    params: [{ key: "maLength", short: "MA", label: "MA khối lượng – số phiên", type: "int", default: 20, min: 1, max: 500 }],
    plots: [
      // colorBy: tô theo hướng nến chứ không theo dấu khối lượng; bare: chú thích chỉ ghi số
      { key: "volume", label: "Khối lượng", type: "histogram", color: "#26a69a", color2: "#ef5350", alpha: 0.6, colorBy: "direction", bare: true },
      { key: "ma", label: (p) => `MA ${p.maLength}`, color: "#2962ff", visible: false },
    ],
    label: () => "Khối lượng",
    compute: volume,
  });
})(globalThis.Indicators);
