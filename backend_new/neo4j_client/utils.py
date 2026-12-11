# neo4j_client.py
from neo4j import GraphDatabase
import os

url = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
usr = os.getenv("NEO4J_USER", "neo4j")
psw = os.getenv("NEO4J_PASSWORD", "")
kg = os.getenv("NEO4J_DATABASE", "neo4j")

def load_world_by_name(user_id, world_name):
    driver = GraphDatabase.driver(url, auth=(usr, psw))
    cypher = """
    MATCH (u:User {id: $user_id})-[:CREATED]->(w:World {name: $world_name})
    RETURN w.name AS name, w.theme AS theme, w.era AS era, w.locations AS locations, w.world_rules AS world_rules, w.visual_style AS visual_style
    """
    try:
        with driver.session(database=kg) as session:
            result = session.run(cypher, {"user_id": user_id, "world_name": world_name})
            record = result.single()
            if record:
                return dict(record)
            return None
    finally:
        driver.close()

def load_ocs_by_names(user_id, oc_names):
    driver = GraphDatabase.driver(url, auth=(usr, psw))
    cypher = """
    MATCH (u:User {id: $user_id})-[:CREATED]->(c:OC)
    WHERE c.name IN $oc_names
    RETURN c.name AS name, c.gender AS gender, c.age AS age, c.appearance AS appearance, c.ability AS ability, c.personality AS personality
    """
    try:
        with driver.session(database=kg) as session:
            result = session.run(cypher, {"user_id": user_id, "oc_names": oc_names})
            return [dict(record) for record in result]
    finally:
        driver.close()

def save_story_to_neo4j(user_id, story_id, story_title, messages):
    driver = GraphDatabase.driver(url, auth=(usr, psw))
    cypher = """
    MERGE (u:User {id: $user_id})
    CREATE (s:Story {id: $story_id, title: $story_title, messages: $messages})
    MERGE (u)-[:CREATED]->(s)
    """
    try:
        with driver.session(database=kg) as session:
            session.run(cypher, {
                "user_id": user_id,
                "story_id": story_id,
                "story_title": story_title,
                "messages": messages
            })
    finally:
        driver.close()
