// Runs in the isolated world. Return only a success flag.
function fillPrompt(host, flow, prompt, expires) {
  if (location.protocol !== 'https:' || location.host !== host ||
      location.username || location.password || Date.now() >= expires) return false;
  if (flow && host !== 'flow.google.com') return false;

  function eligible(el) {
    if (!el || !el.matches('textarea,input[type="text"],input:not([type]),[contenteditable="true"]') ||
        el.matches(':disabled,[readonly],[aria-disabled="true"],[aria-readonly="true"]') ||
        el.closest('[hidden],[inert],[aria-hidden="true"]') ||
        !el.checkVisibility({checkOpacity:true, checkVisibilityCSS:true}) ||
        !el.getClientRects().length) return false;
    const hints = ['aria-label','placeholder','name','id','data-placeholder','autocomplete']
      .map(key => el.getAttribute(key) || '').join(' ');
    if (/pass|senha|token|secret|segredo|otp|login|email|e-mail|cart[aã]o|card|cvv|cvc|pin\b|cpf|auth|api.?key|chave|c[oó]digo|one.time|billing|credit|iban/i.test(hints) ||
        el.closest('form')?.querySelector('input[type="password"],[autocomplete="one-time-code"]') ||
        !['','off'].includes(el.getAttribute('autocomplete') || '')) return false;
    const editor = el.isContentEditable;
    if (editor && (el.parentElement?.isContentEditable || el.querySelector('input,textarea,button'))) return false;
    if (!/\bprompt\b|descreva|describe/i.test(hints) &&
        !(flow && editor && el.matches('[data-slate-editor="true"]'))) return false;
    if (flow && editor && el.matches('[data-slate-editor=true]') &&
        el.querySelector('[data-slate-zero-width]') &&
        !el.querySelector('[data-slate-string],[data-slate-void]')) return true;
    return editor ? el.matches(':empty') || el.matches(':has(> br:only-child)')
      : el.matches(':placeholder-shown') && (el.maxLength < 0 || prompt.length <= el.maxLength);
  }

  const candidates = flow
    ? [...document.querySelectorAll('textarea,input,[contenteditable="true"]')].filter(eligible)
    : [document.activeElement].filter(eligible);
  if (candidates.length !== 1) return false;
  const field = candidates[0];
  field.focus();
  if (document.activeElement !== field || !eligible(field) || Date.now() >= expires) return false;
  if (field.isContentEditable) {
    return document.execCommand('insertText', false, prompt);
  }
  const proto = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(field, prompt);
  field.dispatchEvent(new Event('input', {bubbles:true}));
  return true;
}
