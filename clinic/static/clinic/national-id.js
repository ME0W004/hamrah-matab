for (const input of document.querySelectorAll("[data-national-id]")) {
  const hint = document.getElementById(input.id + "_helptext");
  const original = hint.textContent;
  hint.setAttribute("aria-live", "polite");

  input.addEventListener("blur", () => {
    const digits = input.value.trim().replace(/[۰-۹٠-٩]/g, digit => {
      const code = digit.charCodeAt(0);
      return String(code >= 0x06f0 ? code - 0x06f0 : code - 0x0660);
    });
    const hasFormat = /^[0-9]{10}$/.test(digits) && new Set(digits).size > 1;
    const weighted = [...digits.slice(0, 9)].reduce((sum, digit, index) => sum + Number(digit) * (10 - index), 0);
    const remainder = weighted % 11;
    const valid = hasFormat && Number(digits[9]) === (remainder < 2 ? remainder : 11 - remainder);
    hint.textContent = digits && !valid ? "کد ملی واردشده را بررسی کنید." : original;
  });
}
