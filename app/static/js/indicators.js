/* Chỉ báo kỹ thuật tính từ mảng giá đóng cửa. Mỗi hàm trả mảng cùng độ dài, ô chưa đủ dữ liệu = null. */

const Indicators = {
  sma(values, period) {
    const out = new Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i++) {
      sum += values[i];
      if (i >= period) sum -= values[i - period];
      if (i >= period - 1) out[i] = sum / period;
    }
    return out;
  },

  /* RSI theo Wilder (cùng cách tính với TradingView). */
  rsi(values, period = 14) {
    const out = new Array(values.length).fill(null);
    if (values.length <= period) return out;

    const toRsi = (gain, loss) => (loss === 0 ? 100 : 100 - 100 / (1 + gain / loss));

    let gain = 0;
    let loss = 0;
    for (let i = 1; i <= period; i++) {
      const d = values[i] - values[i - 1];
      if (d >= 0) gain += d; else loss -= d;
    }
    gain /= period;
    loss /= period;
    out[period] = toRsi(gain, loss);

    for (let i = period + 1; i < values.length; i++) {
      const d = values[i] - values[i - 1];
      gain = (gain * (period - 1) + (d > 0 ? d : 0)) / period;
      loss = (loss * (period - 1) + (d < 0 ? -d : 0)) / period;
      out[i] = toRsi(gain, loss);
    }
    return out;
  },
};
