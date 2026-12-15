// react-icons 5.3 references the pre-React 19 global JSX.Element.
declare namespace JSX {
  type Element = import("react").JSX.Element;
}
