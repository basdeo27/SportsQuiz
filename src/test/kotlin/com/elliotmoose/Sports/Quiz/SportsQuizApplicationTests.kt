package com.elliotmoose.Sports.Quiz

import org.junit.jupiter.api.Test
import org.springframework.boot.test.context.SpringBootTest

@SpringBootTest(properties = ["quiz.storage=local"])
class SportsQuizApplicationTests {

	@Test
	fun contextLoads() {
	}

}
