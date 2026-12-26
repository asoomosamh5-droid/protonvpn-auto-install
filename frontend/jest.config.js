/** @type {import('jest').Config} */
module.exports = {
  testEnvironment: "jsdom",
  transform: {
    "^.+\\.tsx?$": ["ts-jest", { tsconfig: { jsx: "react-jsx" } }],
  },
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
    "^@/components/ui/(.*)$": "<rootDir>/src/components/ui/$1",
    "^@/lib/(.*)$": "<rootDir>/src/lib/$1",
  },
  testMatch: ["**/?(*.)+(spec|test).[tj]s?(x)", "**/__tests__/**/*?(*.).[tj]s?(x)"],
};
