package com.parivesh.poc.service;

import org.bson.Document;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.mongodb.core.MongoTemplate;
import org.springframework.data.mongodb.core.query.Criteria;
import org.springframework.data.mongodb.core.query.Field;
import org.springframework.data.mongodb.core.query.Query;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

@Service
public class KnowledgeContextService {

    private static final Logger log = LoggerFactory.getLogger(KnowledgeContextService.class);

    private final MongoTemplate mongoTemplate;
    private final String collectionName;
    private final int maxSnippets;
    private final int maxSnippetChars;

    public KnowledgeContextService(
            MongoTemplate mongoTemplate,
            @Value("${support.knowledge.collection-name:knowledge_documents}") String collectionName,
            @Value("${support.knowledge.max-snippets:3}") int maxSnippets,
            @Value("${support.knowledge.max-snippet-chars:320}") int maxSnippetChars
    ) {
        this.mongoTemplate = mongoTemplate;
        this.collectionName = collectionName;
        this.maxSnippets = Math.max(1, maxSnippets);
        this.maxSnippetChars = Math.max(120, maxSnippetChars);
    }

    public String enrichTicketText(String ticketText) {
        if (ticketText == null || ticketText.isBlank()) {
            return ticketText;
        }

        List<String> snippets = findRelevantSnippets(ticketText, maxSnippets);
        if (snippets.isEmpty()) {
            log.info("Knowledge lookup found no matching snippets for incoming ticket text");
            return ticketText;
        }

        log.info("Knowledge lookup matched {} snippet(s) from collection '{}'", snippets.size(), collectionName);

        StringBuilder context = new StringBuilder();
        context.append(ticketText).append("\n\n")
                .append("Relevant knowledge from internal MongoDB knowledge base:");
        for (int i = 0; i < snippets.size(); i++) {
            context.append("\n").append(i + 1).append(") ").append(snippets.get(i));
        }
        return context.toString();
    }

    public List<String> findRelevantSnippets(String queryText, int limit) {
        if (queryText == null || queryText.isBlank()) {
            return List.of();
        }

        List<String> terms = extractTerms(queryText);
        if (terms.isEmpty()) {
            return List.of();
        }

        try {
            Query query = new Query();
            query.addCriteria(Criteria.where("is_active").is(true));

            List<Criteria> anyTerm = new ArrayList<>();
            for (String term : terms) {
                Pattern p = Pattern.compile(Pattern.quote(term), Pattern.CASE_INSENSITIVE);
                anyTerm.add(Criteria.where("title").regex(p));
                anyTerm.add(Criteria.where("content").regex(p));
                anyTerm.add(Criteria.where("chunks.chunk_text").regex(p));
                anyTerm.add(Criteria.where("tags").in(term));
            }
            query.addCriteria(new Criteria().orOperator(anyTerm.toArray(new Criteria[0])));

            int queryLimit = Math.max(limit, 1) * 4;
            query.limit(queryLimit);

            Field fields = query.fields();
            fields.include("title");
            fields.include("doc_type");
            fields.include("category");
            fields.include("content");
            fields.include("chunks.chunk_text");

            List<Document> docs = mongoTemplate.find(query, Document.class, collectionName);

            return docs.stream()
                    .map(doc -> toRankedSnippet(doc, terms))
                    .filter(r -> r.score() > 0)
                    .sorted(Comparator.comparingInt(RankedSnippet::score).reversed())
                    .limit(Math.max(1, limit))
                    .map(RankedSnippet::text)
                    .toList();
        } catch (Exception ex) {
            log.warn("Knowledge lookup failed for collection '{}': {}", collectionName, ex.getMessage());
            // Knowledge lookup is best-effort; AI call should continue without this context.
            return List.of();
        }
    }

    private RankedSnippet toRankedSnippet(Document doc, List<String> terms) {
        String title = stringValue(doc.get("title"));
        String docType = stringValue(doc.get("doc_type"));
        String category = stringValue(doc.get("category"));
        String content = stringValue(doc.get("content"));
        String chunk = firstMatchingChunk(doc, terms);
        String source = chunk.isBlank() ? content : chunk;

        int score = scoreText(title, terms) * 2 + scoreText(source, terms);
        if (score <= 0) {
            return new RankedSnippet("", 0);
        }

        String snippet = source.length() > maxSnippetChars
                ? source.substring(0, maxSnippetChars) + "..."
                : source;
        String label = (title.isBlank() ? "Knowledge" : title)
                + (docType.isBlank() ? "" : " [" + docType + "]")
                + (category.isBlank() ? "" : " (" + category + ")");

        return new RankedSnippet(label + ": " + snippet.replaceAll("\\s+", " ").trim(), score);
    }

    @SuppressWarnings("unchecked")
    private String firstMatchingChunk(Document doc, List<String> terms) {
        Object rawChunks = doc.get("chunks");
        if (!(rawChunks instanceof List<?> chunks)) {
            return "";
        }

        for (Object chunkObj : chunks) {
            if (!(chunkObj instanceof Document chunkDoc)) {
                continue;
            }
            String chunkText = stringValue(chunkDoc.get("chunk_text"));
            if (scoreText(chunkText, terms) > 0) {
                return chunkText;
            }
        }

        return "";
    }

    private int scoreText(String text, List<String> terms) {
        if (text == null || text.isBlank()) {
            return 0;
        }
        String lower = text.toLowerCase(Locale.ROOT);
        int score = 0;
        for (String term : terms) {
            if (lower.contains(term.toLowerCase(Locale.ROOT))) {
                score++;
            }
        }
        return score;
    }

    private List<String> extractTerms(String queryText) {
        String normalized = queryText.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9 ]", " ");
        String[] parts = normalized.split("\\s+");
        Set<String> unique = new LinkedHashSet<>();
        for (String p : parts) {
            if (p.length() >= 3) {
                unique.add(p);
            }
            if (unique.size() >= 8) {
                break;
            }
        }
        return new ArrayList<>(unique);
    }

    private String stringValue(Object raw) {
        return raw == null ? "" : String.valueOf(raw).trim();
    }

    private record RankedSnippet(String text, int score) {
    }
}