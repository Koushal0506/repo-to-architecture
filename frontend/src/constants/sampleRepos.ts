export interface SampleRepo {
  label: string;
  url: string;
  language: string;
  description: string;
}

/**
 * Small, public GitHub repositories (< 150 files) verified against the live backend.
 */
export const SAMPLE_REPOS: SampleRepo[] = [
  {
    label: "fastapi-crud-async",
    url: "https://github.com/testdrivenio/fastapi-crud-async",
    language: "Python",
    description: "FastAPI async CRUD app with SQLAlchemy models",
  },
  {
    label: "node-express-realworld",
    url: "https://github.com/gothinkster/node-express-realworld-example-app",
    language: "JavaScript",
    description: "Express + Mongoose REST API",
  },
  {
    label: "next-template",
    url: "https://github.com/shadcn-ui/next-template",
    language: "TypeScript",
    description: "Next.js + Tailwind TypeScript starter",
  },
  {
    label: "gs-rest-service",
    url: "https://github.com/spring-guides/gs-rest-service",
    language: "Java",
    description: "Spring Boot REST service guide",
  },
];
