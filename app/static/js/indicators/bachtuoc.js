/* Bạch tuộc – CHỜ CÔNG THỨC GỐC
 * Người dùng sẽ gửi code AFL gốc (AmiBroker). Chưa có code thì không đoán công thức, và không dùng "Octopus Indicator" của
 * TradingView vì đó là chỉ báo khác (yêu cầu ngày 24/12/2026). Tới lúc đó chỉ báo này chỉ giữ chỗ một khung trống trong nhóm 3.
 * Hình dạng để đối chiếu khi có code (không phải công thức): các đường đối xứng qua 0, thang khoảng −100 tới 100.
 * Công thức: docs/cong-thuc-chi-bao-ky-thuat.md#17-bạch-tuộc
 */

(function (I) {
  "use strict";

  I.register({
    id: "bachtuoc",
    name: "Bạch tuộc (chờ công thức gốc)",
    short: "Bạch tuộc",
    desc: "chưa có công thức: đang chờ code AFL gốc, khung này để trống.",
    keywords: "bach tuoc tam ly thi truong",
    pane: "own",
    params: [],
    plots: [{ key: "wait", label: "Bạch tuộc", color: "#787b86", bare: true }], // đường rỗng: giữ khung trên biểu đồ
    label: () => "Bạch tuộc · chờ công thức gốc", // tên ở góc khung, trên biểu đồ web lẫn trang backtest
    compute: (candles) => ({ wait: new Array(candles.length).fill(null) }),
  });
})(globalThis.Indicators);
