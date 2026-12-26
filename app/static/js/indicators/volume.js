/* Khối lượng (Volume)
 * Dùng để: xem khối lượng giao dịch từng phiên; cột xanh là phiên tăng (C ≥ O), đỏ là phiên giảm.
 * Không có trong docs/cong-thuc-chi-bao-ky-thuat.md. Kèm đường trung bình (MA khối lượng, SMA n phiên) để biết phiên nào giao
 * dịch nhiều hơn mức thường thấy. Hai con số luôn hiện trên chú thích (pinValues), như trang backtest.
 * Mặc định nằm ngay trong khung nến (home: "over"), ở dải dưới đáy, nền trong suốt; chỗ cột và nến chồng nhau thì cột nằm trên
 * (front), cột hơi trong nên vẫn thấy nến bên dưới (người dùng chọn ngày 22/12/2026; trước đó là pane riêng, rồi cột nằm sau nến).
 * Mọi con số của một mã ghi cùng một đơn vị K / M / B theo mức thường thấy của mã đó (unitOf trong chart-indicators.js).
 * Nút ⧉ trên chú thích tách ra pane riêng; khi đó nó luôn là pane dưới cùng (pinBottom), còn khi chồng lên nến thì là dải dưới cùng.
 * Chỉ báo mặc định (builtin): luôn có, cài đặt được nhưng không xóa. Bật / tắt bằng nút 👁 trên
 * chú thích hoặc bấm vào nó trong hộp tìm chỉ báo. Tắt là gỡ hẳn (collapseHidden); dòng "Khối lượng" lên góc
 * pane giá để bật lại.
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
    home: "over", // chỗ đặt mặc định ở cả trang thường và toàn màn hình, xem readPlaces trong chart-indicators.js
    front: true, // chồng lên nến thì cột nằm trên nến
    paneHeight: 110, // khi người dùng tách ra pane riêng
    pinBottom: true,
    builtin: true,
    collapseHidden: true,
    format: "volume",
    pinValues: true,
    params: [{ key: "maLength", short: "MA", label: "MA khối lượng – số phiên", type: "int", default: 20, min: 1, max: 500 }],
    plots: [
      // colorBy: tô theo hướng nến chứ không theo dấu khối lượng; bare: chú thích chỉ ghi số
      // alpha 0,6: rõ như khi còn ở pane riêng (người dùng chọn lại ngày 22/12/2026), vẫn đủ trong để thấy nến bên dưới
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
