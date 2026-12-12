package com.example.oidc;

import java.util.List;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

/** MyBatis mapper over the fixture's tables. */
@Mapper
interface RowMapper {
  @Insert("INSERT INTO ordns.orders (id, body) VALUES (#{id}, #{body})")
  int insertOrder(@Param("id") String id, @Param("body") String body);

  @Select("SELECT body FROM ordns.orders WHERE id = #{id}")
  String orderBody(@Param("id") String id);

  @Insert("INSERT INTO invns.stock (id, body) VALUES (#{id}, #{body})")
  int insertStock(@Param("id") String id, @Param("body") String body);

  @Select("SELECT id FROM oidcns.docs")
  List<String> docIds();

  @Update("UPDATE oidcns.docs SET body = #{body} WHERE id = #{id}")
  int updateDoc(@Param("id") String id, @Param("body") String body);
}
