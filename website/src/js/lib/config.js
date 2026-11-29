// Site configuration. Values that change per deploy come from Vite env vars
// (VITE_*), set in website/.env.production or on the build command line.

const env = import.meta.env;

/**
 * Card payments run through SeamlessChex's card gateway (an NMI-platform
 * gateway: Collect.js hosted fields + /api/transact.php on the server).
 *
 *   off   – card is shown as "coming soon"; checkout offers crypto via WhatsApp.
 *           This is the production default until the merchant account is live.
 *   demo  – our own look-alike fields, NOTHING leaves the browser, orders are
 *           simulated. Local development and preview builds only.
 *   live  – Collect.js iframes; the card number never touches our pages or
 *           servers. Needs VITE_CARD_TOKENIZATION_KEY (a PUBLIC key — it can only
 *           create single-use tokens) and VITE_API_BASE for the order endpoint.
 */
const cardMode = (env.VITE_CARD_MODE || (env.DEV ? 'demo' : 'off')).toLowerCase();

export const SITE = {
  name: 'Northline Group',
  email: 'jordan@northlinesupplies.com',
  whatsapp: '85292909474',
  apiBase: (env.VITE_API_BASE || '').replace(/\/$/, ''),
  payments: {
    card: {
      mode: ['off', 'demo', 'live'].includes(cardMode) ? cardMode : 'off',
      tokenizationKey: env.VITE_CARD_TOKENIZATION_KEY || '',
      // Confirm the exact host with SeamlessChex when the account is approved; the
      // integration portal lives on seamlesschex.transactiongateway.com.
      collectJsUrl: env.VITE_COLLECT_JS_URL || 'https://seamlesschex.transactiongateway.com/token/Collect.js',
      brands: ['visa', 'mastercard', 'amex', 'discover'],
    },
    // Pay-by-bank through SeamlessChex's ACH checkout. Off until approved.
    bank: { enabled: env.VITE_BANK_ENABLED === 'true' },
    crypto: { enabled: true },
  },
};

export const IS_DEMO = SITE.payments.card.mode === 'demo';
