/* Khối lượng (Volume)
 * Dùng để: xem khối lượng giao dịch từng phiên; cột xanh là phiên tăng (C ≥ O), đỏ là phiên giảm.
 * Không có trong docs/cong-thuc-chi-bao-ky-thuat.md. Kèm đường trung bình (MA khối lượng, SMA n phiên) để biết phiên nào giao
 * dịch nhiều hơn mức thường thấy. Hai con số luôn hiện trên chú thích (pinValues), như trang backtest.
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
    pinValues: true,
    params: [{ key: "maLength", short: "MA", label: "MA khối lượng – số phiên", type: "int", default: 20, min: 1, max: 500 }],
    plots: [
      // colorBy: tô theo hướng nến chứ không theo dấu khối lượng; bare: chú thích chỉ ghi số
      { key: "volume", label: "Khối lượng", type: "histogram", color: "#26a69a", color2: "#ef5350", alpha: 0.6, colorBy: "direction", bare: true },
      {
        key: "ma", label: (p) => `MA ${p.maLength}`, color: "#2962ff", width: 2,
        note: (p) => `Khối lượng trung bình của ${p.maLength} nến gần nhất, tính cả nến đang xem. Cột cao hơn đường này là giao dịch nhiều hơn mức thường thấy. Nến đang chạy chưa đủ khối lượng nên cột cuối thường thấp hơn thật.`,
      },
    ],
    label: () => "Khối lượng",
    compute: volume,
  });
})(globalThis.Indicators);
