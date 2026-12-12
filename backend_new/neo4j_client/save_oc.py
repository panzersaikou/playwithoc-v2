from neo4j import GraphDatabase
import os


url = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
usr = os.getenv("NEO4J_USER", "neo4j")
psw = os.getenv("NEO4J_PASSWORD", "")
kg = os.getenv("NEO4J_DATABASE", "neo4j")
default_id = "user123"



def save_oc_to_neo4j(user_id, oc_data):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MERGE (u:User {id: $user_id})
    MERGE (c:OC {name: $name})
    ON CREATE SET c.gender=$gender,
                  c.age=$age,
                  c.appearance=$appearance,
                  c.ability=$ability,
                  c.personality=$personality,
                  c.image_path=$image_path,
                  c.createdAt=timestamp()
    ON MATCH SET c.gender=$gender,
                 c.age=$age,
                 c.appearance=$appearance,
                 c.ability=$ability,
                 c.personality=$personality,
                 c.image_path=$image_path,
                 c.updatedAt=timestamp()
    MERGE (u)-[:CREATED]->(c)
    """

    with driver.session(database=kg) as session:
        session.run(cypher, {
            "user_id": user_id,
            "name": oc_data["name"],
            "gender": oc_data["gender"],
            "age": oc_data["age"],
            "appearance": oc_data["appearance"],
            "ability": oc_data["ability"],
            "personality": oc_data["personality"],
            "image_path": oc_data.get("image_path", "")
        })

    driver.close()

def save_world_to_neo4j(user_id, world_data):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MERGE (w:World {name: $name})
    ON CREATE SET w.theme=$theme, w.era=$era, w.locations=$locations,
                  w.world_rules=$world_rules, w.visual_style=$visual_style,
                  w.createdAt=timestamp()
    ON MATCH SET w.theme=$theme, w.era=$era, w.locations=$locations,
                w.world_rules=$world_rules, w.visual_style=$visual_style,
                w.updatedAt=timestamp()

    MERGE (u:User {id: $user_id})
    MERGE (u)-[:CREATED]->(w)
    """

    with driver.session(database=kg) as session:
        session.run(cypher, {
            "name": world_data.get("name"),
            "theme": world_data.get("theme"),
            "era": world_data.get("era"),
            "locations": world_data.get("locations"),
            "world_rules": world_data.get("world_rules"),
            "visual_style": world_data.get("visual_style"),
            "user_id": user_id
        })

    driver.close()




def query_all_oc(user_id=default_id):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MATCH (u:User {id: $user_id})-[:CREATED]->(c:OC)
    RETURN c.name AS name,
           c.gender AS gender,
           c.age AS age,
           c.appearance AS appearance,
           c.ability AS ability,
           c.personality AS personality,
           c.image_path AS image_path
    ORDER BY c.name
    """

    try:
        with driver.session(database=kg) as session:
            result = session.run(cypher, {"user_id": user_id})
            oc_list = []
            for record in result:
                oc_list.append({
                    "name": record["name"],
                    "gender": record["gender"],
                    "age": record["age"],
                    "appearance": record["appearance"],
                    "ability": record["ability"],
                    "personality": record["personality"],
                    "image_path": record["image_path"]
                })
        return oc_list
    except Exception as e:
        raise Exception(f"查询角色失败：{e}")
    finally:
        driver.close()


def update_oc_image(user_id, oc_name, image_path):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MATCH (u:User {id: $user_id})-[:CREATED]->(c:OC {name: $oc_name})
    SET c.image_path = $image_path,
        c.updatedAt = timestamp()
    RETURN c.name AS name,
           c.image_path AS image_path
    """

    try:
        with driver.session(database=kg) as session:
            record = session.run(cypher, {
                "user_id": user_id,
                "oc_name": oc_name,
                "image_path": image_path,
            }).single()
            if not record:
                raise Exception("OC not found")
            return {
                "name": record["name"],
                "image_path": record["image_path"],
            }
    except Exception as e:
        raise Exception(f"更新角色图片失败：{e}")
    finally:
        driver.close()


def delete_oc(user_id, oc_name):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MATCH (u:User {id: $user_id})-[r:CREATED]->(c:OC {name: $oc_name})
    DELETE r
    WITH c
    OPTIONAL MATCH (other:User)-[:CREATED]->(c)
    WITH c, count(other) AS remaining_refs
    FOREACH (_ IN CASE WHEN remaining_refs = 0 THEN [1] ELSE [] END | DETACH DELETE c)
    RETURN remaining_refs AS remaining_refs
    """

    try:
        with driver.session(database=kg) as session:
            record = session.run(cypher, {
                "user_id": user_id,
                "oc_name": oc_name,
            }).single()
            if not record:
                raise Exception("OC not found")
            return {
                "name": oc_name,
                "deleted": True,
                "detached_only": record["remaining_refs"] > 0,
            }
    except Exception as e:
        raise Exception(f"删除角色失败：{e}")
    finally:
        driver.close()

def query_world(user_id="default_id"):
    driver = GraphDatabase.driver(url, auth=(usr, psw))

    cypher = """
    MATCH (u:User {id: $user_id})-[:CREATED]->(w:World)
    RETURN w.name AS name,
           w.theme AS theme,
           w.era AS era,
           w.locations AS locations,
           w.world_rules AS world_rules,
           w.visual_style AS visual_style
    ORDER BY w.name
    """

    try:
        with driver.session(database=kg) as session:
            result = session.run(cypher, {"user_id": user_id})
            world_list = []
            for record in result:
                world_list.append({
                    "name": record["name"],
                    "theme": record["theme"],
                    "era": record["era"],
                    "locations": record["locations"],
                    "world_rules": record["world_rules"],
                    "visual_style": record["visual_style"]
                })
        return world_list
    except Exception as e:
        raise Exception(f"查询世界观失败：{e}")
    finally:
        driver.close()


def oc_name_taken(name):
    """The existing Neo4j schema identifies OC nodes by name across libraries."""
    with GraphDatabase.driver(url, auth=(usr, psw)) as driver:
        with driver.session(database=kg) as session:
            return session.run("MATCH (c:OC) WHERE toLower(c.name) = toLower($name) RETURN 1 LIMIT 1",
                               name=name).single() is not None
