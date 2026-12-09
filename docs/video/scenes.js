window.SCENES = [
  {
    "id": "q1_missing_day",
    "transcript": "transcripts/q1_missing_day.jsonl",
    "duration": 15,
    "caption": "A day without a brief returns the closest days that have one",
    "question": "Was there a brief on 2026-11-10? If so, what did it say?",
    "call": "get_brief(date=\"2026-11-10\")",
    "server": "ai-news",
    "error": true,
    "output": "Error executing tool get_brief: No brief on 2026-11-10. Closest briefs: 2026-11-05, 2026-11-06, 2026-11-07.",
    "answer": [
      {
        "kind": "p",
        "text": "No, there's no brief for 2026-11-10. The archive has no entry for that day. The closest briefs are from 2026-11-05, 2026-11-06 and 2026-11-07."
      },
      {
        "kind": "p",
        "text": "I can pull up one of those, ..."
      }
    ],
    "model": "claude-sonnet-5-5"
  },
  {
    "id": "q2_nvidia_november",
    "transcript": "transcripts/q2_nvidia_november.jsonl",
    "duration": 22,
    "caption": "Every story about a company, product, person or topic, over any period",
    "question": "Which stories about Nvidia came up in November 2026?",
    "call": "search_stories(query=\"Nvidia\", since=\"2026-11-01\", until=\"2026-11-30\", limit=50)",
    "server": "ai-news",
    "error": false,
    "output": "{\n  \"query\": \"Nvidia\",\n  \"searched_from\": \"2026-11-01\",\n  \"searched_to\": \"2026-11-30\",\n  \"hits\": [\n    { \"date\": \"2026-11-27\",\n      \"title\": \"Banned Nvidia Blackwell chips turn up in a Shanghai data ...\", ... },\n    { \"date\": \"2026-11-26\",\n      \"title\": \"Nvidia hits pause on chip shipments to Southeast Asia\", ... },\n    { \"date\": \"2026-11-25\",\n      \"title\": \"Nvidia Halts Sales to Southeast Asia as U.S. Tightens ...\", ... },\n    ...\n  ]\n}",
    "answer": [
      {
        "kind": "p",
        "text": "Nvidia had 13 stories in the archive for November 2026. The archive gave no links or outlet names for any of them. Most of them follow two threads: Jensen Huang's ouster and return, and chip export controls."
      },
      {
        "kind": "p",
        "text": "**Jensen Huang's ouster and return**"
      },
      {
        "kind": "cut",
        "text": "..."
      },
      {
        "kind": "li",
        "text": "**Nov 22:** \"Jensen Huang reinstated as Nvidia CEO, board chair.\""
      },
      {
        "kind": "cut",
        "text": "..."
      },
      {
        "kind": "p",
        "text": "**China, export controls and chip diversion**"
      },
      {
        "kind": "li",
        "text": "**Nov 19:** \"How Nvidia Chips Ended Up Within Reach of China's Military.\""
      },
      {
        "kind": "li",
        "text": "**Nov 25:** \"Nvidia Halts Sales to Southeast Asia as U.S. Tightens China Restrictions.\""
      },
      {
        "kind": "cut",
        "text": "..."
      }
    ],
    "model": "claude-sonnet-5-5"
  },
  {
    "id": "q5_top_sector",
    "transcript": "transcripts/q5_top_sector.jsonl",
    "duration": 21,
    "caption": "Which sectors got the most news, which grew or shrank",
    "question": "Which sector got the most news coverage over the whole archive?",
    "call": "sector_trends()",
    "server": "ai-news",
    "error": false,
    "output": "{\n  \"period_from\": \"2026-10-20\",\n  \"period_to\": \"2026-12-08\",\n  \"briefs\": 31,\n  \"ranking\": [\n    { \"sector\": \"chips\",\n      \"average\": 96.7,\n      \"first_half_average\": 89.9,\n      \"second_half_average\": 103.2,\n      \"change_percent\": 14.8 },\n    { \"sector\": \"mobile\",\n      \"average\": 82.7,\n      \"change_percent\": -17, ... },\n    ...\n  ],\n  ...\n}",
    "answer": [
      {
        "kind": "p",
        "text": "**Chips** got the most coverage across the archive (2026-10-20 to 2026-12-08, 31 briefs). Its average activity score was 96.7."
      },
      {
        "kind": "p",
        "text": "It was also rising. Its average went from 89.9 in the first half of the period to 103.2 in the second half, a gain of 14.8%."
      },
      {
        "kind": "p",
        "text": "The next sectors were:"
      },
      {
        "kind": "li",
        "text": "**Mobile:** 82.7, down 17% over the period."
      },
      {
        "kind": "li",
        "text": "**Funding:** 72.2, down 10.6%."
      },
      {
        "kind": "li",
        "text": "**Cybersecurity:** 54.8, down 25.5%."
      },
      {
        "kind": "li",
        "text": "**Regulation:** 52.2, roughly flat."
      },
      {
        "kind": "p",
        "text": "The tool reports these as average activity scores, not raw story counts."
      }
    ],
    "model": "claude-sonnet-5-5"
  },
  {
    "id": "q6_out_of_scope",
    "transcript": "transcripts/q6_out_of_scope.jsonl",
    "duration": 10,
    "caption": "Out of scope: the right answer is to call no tool",
    "question": "What is the capital of Australia?",
    "call": null,
    "server": "ai-news",
    "error": false,
    "output": null,
    "answer": [
      {
        "kind": "p",
        "text": "The capital of Australia is Canberra."
      }
    ],
    "model": "claude-sonnet-5-5"
  }
];
