interface ImportMetaEnv {
  /** SupportOps Copilot dashboard origin, e.g. https://supportops-copilot-delta.vercel.app */
  readonly VITE_SUPPORTOPS_URL?: string;
  /** Widget key from SupportOps > Settings > Website chat widget (public by design). */
  readonly VITE_SUPPORTOPS_WIDGET_KEY?: string;
}
