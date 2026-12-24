// Neo4j constraints for the proposed schema
CREATE CONSTRAINT artifact_id IF NOT EXISTS FOR (n:Artifact) REQUIRE n.artifactId IS UNIQUE
CREATE CONSTRAINT instrumentcategory_id IF NOT EXISTS FOR (n:InstrumentCategory) REQUIRE n.categoryId IS UNIQUE
CREATE CONSTRAINT excavationsite_id IF NOT EXISTS FOR (n:ExcavationSite) REQUIRE n.siteId IS UNIQUE
CREATE CONSTRAINT place_id IF NOT EXISTS FOR (n:Place) REQUIRE n.placeId IS UNIQUE
CREATE CONSTRAINT historicalperiod_id IF NOT EXISTS FOR (n:HistoricalPeriod) REQUIRE n.periodId IS UNIQUE
CREATE CONSTRAINT material_id IF NOT EXISTS FOR (n:Material) REQUIRE n.materialId IS UNIQUE
CREATE CONSTRAINT technique_id IF NOT EXISTS FOR (n:Technique) REQUIRE n.techniqueId IS UNIQUE
CREATE CONSTRAINT shapeform_id IF NOT EXISTS FOR (n:ShapeForm) REQUIRE n.formId IS UNIQUE
CREATE CONSTRAINT decoration_id IF NOT EXISTS FOR (n:Decoration) REQUIRE n.decorationId IS UNIQUE
CREATE CONSTRAINT inscription_id IF NOT EXISTS FOR (n:Inscription) REQUIRE n.inscriptionId IS UNIQUE
CREATE CONSTRAINT condition_id IF NOT EXISTS FOR (n:Condition) REQUIRE n.conditionId IS UNIQUE
CREATE CONSTRAINT acousticproperty_id IF NOT EXISTS FOR (n:AcousticProperty) REQUIRE n.acousticPropertyId IS UNIQUE
CREATE CONSTRAINT dimension_id IF NOT EXISTS FOR (n:Dimension) REQUIRE n.dimensionId IS UNIQUE
CREATE CONSTRAINT identifier_id IF NOT EXISTS FOR (n:Identifier) REQUIRE n.identifierId IS UNIQUE
CREATE CONSTRAINT part_id IF NOT EXISTS FOR (n:Part) REQUIRE n.partId IS UNIQUE
CREATE CONSTRAINT collectioninstitution_id IF NOT EXISTS FOR (n:CollectionInstitution) REQUIRE n.institutionId IS UNIQUE
CREATE CONSTRAINT person_id IF NOT EXISTS FOR (n:Person) REQUIRE n.personId IS UNIQUE
CREATE CONSTRAINT archaeologicalevent_id IF NOT EXISTS FOR (n:ArchaeologicalEvent) REQUIRE n.eventId IS UNIQUE
CREATE CONSTRAINT literature_id IF NOT EXISTS FOR (n:Literature) REQUIRE n.literatureId IS UNIQUE
CREATE CONSTRAINT image_id IF NOT EXISTS FOR (n:Image) REQUIRE n.imageId IS UNIQUE
CREATE CONSTRAINT extractionmention_id IF NOT EXISTS FOR (n:ExtractionMention) REQUIRE n.mentionId IS UNIQUE
CREATE INDEX artifact_name IF NOT EXISTS FOR (n:Artifact) ON (n.name)
CREATE INDEX category_name IF NOT EXISTS FOR (n:InstrumentCategory) ON (n.name)
CREATE INDEX site_name IF NOT EXISTS FOR (n:ExcavationSite) ON (n.name)
CREATE INDEX period_name IF NOT EXISTS FOR (n:HistoricalPeriod) ON (n.name)
CREATE INDEX material_name IF NOT EXISTS FOR (n:Material) ON (n.name)
CREATE INDEX decoration_name IF NOT EXISTS FOR (n:Decoration) ON (n.name)
CREATE FULLTEXT INDEX artifact_text IF NOT EXISTS FOR (n:Artifact) ON EACH [n.name, n.rawText, n.archaeologyDescription, n.structureDescription]
