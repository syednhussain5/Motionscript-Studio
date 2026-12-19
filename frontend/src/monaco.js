// Monaco Editor with MotionScript highlighting, completion and theme.
// Only the editor features used here are imported, to keep the bundle small.
import * as monaco from "monaco-editor/editor/editor.api";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import "monaco-editor/editor/contrib/bracketMatching/browser/bracketMatching";
import "monaco-editor/editor/contrib/clipboard/browser/clipboard";
import "monaco-editor/editor/contrib/comment/browser/comment";
import "monaco-editor/editor/contrib/find/browser/findController";
import "monaco-editor/editor/contrib/hover/browser/hoverContribution";
import "monaco-editor/editor/contrib/linesOperations/browser/linesOperations";
import "monaco-editor/editor/contrib/snippet/browser/snippetController2";
import "monaco-editor/editor/contrib/suggest/browser/suggestController";
import "monaco-editor/editor/contrib/wordOperations/browser/wordOperations";

self.MonacoEnvironment = { getWorker: () => new EditorWorker() };

const LANGUAGE = "motionscript";
const COLORS = ["BLACK", "WHITE", "RED", "GREEN", "BLUE", "YELLOW", "ORANGE", "PURPLE", "PINK", "BROWN", "GRAY", "GREY",
  "CYAN", "MAGENTA", "LIME", "TEAL", "NAVY", "MAROON", "OLIVE", "GOLD", "SILVER", "VIOLET", "INDIGO", "CORAL", "SKYBLUE"];

const SNIPPETS = {
  "CREATE CIRCLE": "CREATE CIRCLE ${1:BALL} AT (${2:50}, ${3:100}) RADIUS ${4:20}",
  "CREATE RECTANGLE": "CREATE RECTANGLE ${1:BOX} AT (${2:160}, ${3:125}) SIZE (${4:60}, ${5:40})",
  "CREATE TEXT": 'CREATE TEXT ${1:TITLE} AT (${2:160}, ${3:40}) SIZE ${4:24} VALUE "${5:Hello}"',
  COLOR: "COLOR ${1:BALL} ${2:RED}",
  "MOVE TO": "MOVE ${1:BALL} TO (${2:250}, ${3:100}) IN ${4:2} SECONDS",
  "MOVE THROUGH": "MOVE ${1:BALL} THROUGH (${2:100}, ${3:50}), (${4:200}, ${5:150}) IN ${6:3} SECONDS",
  ROTATE: "ROTATE ${1:BOX} BY ${2:90} DEGREES IN ${3:1} SECOND",
  SCALE: "SCALE ${1:BOX} TO ${2:150} PERCENT IN ${3:1} SECOND",
  WAIT: "WAIT ${1:1} SECOND",
  REPEAT: "REPEAT ${1:3} TIMES\n  $0\nEND",
  PARALLEL: "PARALLEL\n  $0\nEND",
  TRACK: "TRACK\n  $0\nEND",
  DEFINE: "DEFINE ${1:NAME}(${2:OBJECT})\n  $0\nEND",
  CALL: "CALL ${1:NAME}(${2:BALL})",
};

monaco.languages.register({ id: LANGUAGE });
monaco.languages.setLanguageConfiguration(LANGUAGE, {
  comments: { lineComment: "#" },
  brackets: [["(", ")"]],
  autoClosingPairs: [{ open: "(", close: ")" }, { open: '"', close: '"' }],
  indentationRules: {
    increaseIndentPattern: /^\s*(REPEAT|PARALLEL|TRACK|DEFINE)\b/i,
    decreaseIndentPattern: /^\s*END\b/i,
  },
});
monaco.languages.setMonarchTokensProvider(LANGUAGE, {
  ignoreCase: true,
  statements: ["CREATE", "COLOR", "MOVE", "ROTATE", "SCALE", "WAIT", "REPEAT", "PARALLEL", "TRACK", "DEFINE", "CALL", "END"],
  words: ["CIRCLE", "RECTANGLE", "TEXT", "AT", "RADIUS", "SIZE", "VALUE", "TO", "BY", "IN", "OUT", "INOUT", "LINEAR", "EASE",
    "THROUGH", "TIMES", "DEGREES", "PERCENT", "SECOND", "SECONDS", "MS"],
  tokenizer: {
    root: [
      [/#.*/, "comment"],
      [/"[^"]*"?/, "string"],
      [/\d+/, "number"],
      [/[a-z]\w*/, { cases: { "@statements": "keyword", "@words": "type", "@default": "identifier" } }],
    ],
  },
});
monaco.languages.registerCompletionItemProvider(LANGUAGE, {
  provideCompletionItems(model, position) {
    const word = model.getWordUntilPosition(position);
    const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
    const before = model.getLineContent(position.lineNumber).slice(0, word.startColumn - 1);
    const { CompletionItemKind: Kind, CompletionItemInsertTextRule: Rule } = monaco.languages;
    if (/^\s*$/.test(before)) {
      return { suggestions: Object.entries(SNIPPETS).map(([label, insertText]) => ({
        label, insertText, range, kind: Kind.Snippet, insertTextRules: Rule.InsertAsSnippet,
      })) };
    }
    if (/^\s*COLOR\s+\w+\s+$/i.test(before)) {
      return { suggestions: COLORS.map((label) => ({ label, insertText: label, range, kind: Kind.Color, documentation: label })) };
    }
    const objects = [...model.getValue().matchAll(/^\s*CREATE\s+\w+\s+(\w+)/gim)].map((match) => match[1]);
    return { suggestions: [...new Set(objects)].map((label) => ({ label, insertText: label, range, kind: Kind.Variable })) };
  },
});
monaco.editor.defineTheme(LANGUAGE, {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "keyword", foreground: "7fe0d6", fontStyle: "bold" },
    { token: "type", foreground: "9cc7f0" },
    { token: "number", foreground: "f3c677" },
    { token: "string", foreground: "f2a9a0" },
    { token: "identifier", foreground: "f4f8fc" },
    { token: "comment", foreground: "8296b0" },
  ],
  colors: {
    "editor.background": "#172a45",
    "editor.lineHighlightBackground": "#1f3656",
    "editor.lineHighlightBorder": "#00000000",
    "editorLineNumber.foreground": "#6f86a3",
    "editorLineNumber.activeForeground": "#c9d8ea",
    "editor.selectionBackground": "#345b86",
  },
});

export { monaco, LANGUAGE };
