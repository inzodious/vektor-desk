import { useState } from 'react';
import { Icon } from '../components/Icon.jsx';
import { accountLabel } from '../live/context.js';

const SAY = { Quantity: 'Amount', 'Order type': 'Order', 'Time in force': 'Good for' };

export function QuickTicket({ ticket }) {
  const [copied, setCopied] = useState(null);
  const copy = async (key, text) => {
    let ok = true;
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      ok = false;
    }
    setCopied(ok ? key : 'fail');
    setTimeout(() => setCopied(null), 1600);
  };
  return (
    <div className="dk-tk" data-testid="deck-ticket">
      {ticket.fields.map((f) => {
        const shown = f.label === 'Account' ? accountLabel(f.value) : f.value;
        const name = SAY[f.label] || f.label;
        return (
          <button key={f.label} type="button" onClick={() => copy(f.label, shown)} aria-label={`Copy ${name.toLowerCase()}, ${shown}`}>
            <small>{copied === f.label ? 'Copied' : name}</small>
            <b>{shown}</b>
          </button>
        );
      })}
      <button type="button" className="all" onClick={() => copy('all', ticket.text)}>
        <Icon name={copied === 'all' ? 'check' : 'copy'} />
        {copied === 'all' ? 'Copied' : 'Copy all'}
      </button>
      <span className="sr" role="status">
        {copied === 'fail' ? 'The browser blocked the clipboard.' : copied ? 'Copied' : ''}
      </span>
    </div>
  );
}
