// src/componentsLegacy/Homepage/IndexChartsSection.js
import React from 'react'
import { Container, Row, Col } from 'react-bootstrap'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js'
import IndexChartCard from './IndexChartCard'
import { indexChartMaps } from '../../utils/IndexMappings'

ChartJS.register(CategoryScale, LinearScale, BarElement, PointElement, LineElement, Title, Tooltip, Legend)

// The list is shared with the standalone picker (`Markets/IndexChartPicker`), so
// the two can never disagree about which indexes exist. It is in grid order:
// three per row from `lg` up, and a strip to swipe through below that.
const IndexChartsSection = () => (
  <section className="py-0 bg-gray-100">
    <Container fluid className="px-3">
      <Row className="index-chart-strip">
        {indexChartMaps.map(({ value }) => (
          <Col key={value} lg={4} className="pt-3">
            <IndexChartCard index={value} />
          </Col>
        ))}
      </Row>
    </Container>
  </section>
)

export default IndexChartsSection
