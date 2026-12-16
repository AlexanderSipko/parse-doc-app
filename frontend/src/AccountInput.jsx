import React, { useLayoutEffect, useRef } from 'react';
import { accountEdit, groupedAccount } from './accountDisplay.js';

export default function AccountInput({ value, onChange, ...props }) {
  const input = useRef(null);
  const caret = useRef(null);

  useLayoutEffect(() => {
    if (caret.current !== null) {
      input.current.setSelectionRange(caret.current, caret.current);
      caret.current = null;
    }
  });

  function change(event) {
    const { value: text, selectionStart } = event.target;
    const edit = accountEdit(text, selectionStart);
    if (edit.value === (value ?? '')) {
      // Whitespace alone must not confirm an extracted account.
      event.target.value = groupedAccount(value);
      event.target.setSelectionRange(edit.caret, edit.caret);
      return;
    }
    caret.current = edit.caret;
    onChange(edit.value);
  }

  function keyDown(event) {
    if (event.key === ' ') event.preventDefault();
    const node = event.currentTarget;
    const pos = node.selectionStart;
    if (pos !== node.selectionEnd || event.ctrlKey || event.metaKey || event.altKey) return;
    // Delete a digit across a visual separator in a single keystroke.
    if (event.key === 'Backspace' && node.value[pos - 1] === ' ') node.setSelectionRange(pos - 2, pos);
    if (event.key === 'Delete' && node.value[pos] === ' ') node.setSelectionRange(pos, pos + 2);
  }

  function copy(event) {
    const node = event.currentTarget;
    const selection = node.value.slice(node.selectionStart, node.selectionEnd);
    if (!selection) return;
    event.preventDefault();
    event.clipboardData.setData('text/plain', selection.replace(/\s/g, ''));
  }

  return <input {...props} ref={input} type="text" inputMode="numeric" value={groupedAccount(value)}
    onKeyDown={keyDown} onCopy={copy} onChange={change} />;
}
