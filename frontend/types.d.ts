declare module 'react-syntax-highlighter/dist/esm/styles/prism' {
  const styles: Record<string, React.CSSProperties>;
  export = styles;
}

declare module 'react-syntax-highlighter' {
  import type { ComponentType, ReactNode } from 'react';
  export const Prism: ComponentType<Record<string, unknown>>;
  export const Light: ComponentType<Record<string, unknown>>;
  export default function SyntaxHighlighter(props: Record<string, unknown>): ReactNode;
}
